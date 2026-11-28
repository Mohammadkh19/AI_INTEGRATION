"""Challenge 2 (private side): the clinic's own systems. Private data stays here and is read through an API,
only by agents whose access policy allows it. This is an in-memory mock of the real booking and payment systems."""

import itertools
import re
import secrets

from .errors import MinorError, PermissionDenied
from .logger import EventLog, mask_phone

# Access policy (slide 7): each agent gets the least data it needs. No agent ever reads medical records.
ACCESS = {
    "faq": {"public_kb"},
    "booking": {"public_kb", "appointments"},
    "billing": {"public_kb", "invoices"},
    "doctor": {"public_kb", "appointments"},
    "admin": {"public_kb", "appointments", "invoices"},
}
DEPOSITS = {"dermatology": 10, "cardiology": 15, "pediatrics": 10, "general": 10}
VALID_SLOT = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def check_access(agent, resource):
    if resource not in ACCESS.get(agent, set()):
        raise PermissionDenied(f"{agent} agent may not read {resource}")


class ClinicSystems:
    def __init__(self, clock, log=None):
        self.clock = clock
        self.log = log or EventLog()
        self.patients = {"+9613111111": {"id": "P001", "name": "Rana"}, "+9613444444": {"id": "P002", "name": "Omar"}}
        self.staff = {
            "+9613222222": {"role": "doctor", "name": "Dr. Karam", "specialty": "dermatology"},
            "+9613333333": {"role": "admin", "name": "Maya", "specialty": None},
        }
        self.schedule = {
            "dermatology": {"Tuesday": ["15:00", "16:30", "17:15"], "Thursday": ["10:00", "11:30", "16:00"]},
            "cardiology": {"Monday": ["09:00", "10:30"], "Wednesday": ["14:00", "15:30"]},
            "pediatrics": {"Tuesday": ["09:00", "11:00"], "Friday": ["13:00", "14:30"]},
            "general": {
                d: ["09:00", "12:00", "16:00"] for d in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
            },
        }
        self.bookings = {
            "B000": {
                "phone": "+9613444444",
                "patient": "Omar",
                "specialty": "dermatology",
                "day": "Tuesday",
                "time": "15:00",
                "status": "confirmed",
                "note": "booked via WhatsApp",
            },
            "B001": {
                "phone": "+9613111111",
                "patient": "Rana",
                "specialty": "dermatology",
                "day": "Thursday",
                "time": "10:00",
                "status": "no_show",
                "note": "did not attend",
            },
        }
        self.invoices = {"INV-100": {"phone": "+9613111111", "amount": 25, "paid": False}}
        self.payments = {}
        self._ids = itertools.count(2)
        # test hooks
        self.fail_next = 0  # simulate slow API calls (MinorError)
        self.corrupt_next = False  # simulate wrong data from the booking system (MajorError)

    # ---------- helpers ----------
    def _tool(self, agent, tool, **fields):
        self.log.log("tool_call", agent=agent, tool=tool, **fields)

    def _api(self):
        if self.fail_next > 0:
            self.fail_next -= 1
            raise MinorError("booking system timed out")

    def role_of(self, sender, sender_type="person"):
        if sender_type == "agent":
            return "external"
        return self.staff.get(sender, {}).get("role", "patient")

    # ---------- appointments ----------
    def free_slots(self, agent, specialty, day):
        check_access(agent, "appointments")
        self._tool(agent, "free_slots", specialty=specialty, day=day)
        self._api()
        if self.corrupt_next:
            self.corrupt_next = False
            return ["99:99"]
        taken = {
            b["time"]
            for b in self.bookings.values()
            if b["specialty"] == specialty and b["day"] == day and b["status"] in ("confirmed", "pending_deposit")
        }
        return [s for s in self.schedule.get(specialty, {}).get(day, []) if s not in taken]

    def create_booking(self, agent, phone, specialty, day, time):
        check_access(agent, "appointments")
        bid = f"B{next(self._ids):03d}"
        name = self.patients.get(phone, {}).get("name", "Patient")
        self.bookings[bid] = {
            "phone": phone,
            "patient": name,
            "specialty": specialty,
            "day": day,
            "time": time,
            "status": "pending_deposit",
            "note": "booked via assistant",
        }
        self._tool(agent, "create_booking", booking=bid, phone=mask_phone(phone))
        return bid

    def today_list(self, agent, specialty, day):
        check_access(agent, "appointments")
        self._tool(agent, "today_list", specialty=specialty, day=day)
        rows = [
            b for b in self.bookings.values() if b["specialty"] == specialty and b["day"] == day and b["status"] == "confirmed"
        ]
        return sorted(rows, key=lambda b: b["time"])

    def no_shows(self, agent):
        check_access(agent, "appointments")
        self._tool(agent, "no_shows")
        return [b for b in self.bookings.values() if b["status"] == "no_show"]

    # ---------- invoices and payments ----------
    def open_invoices(self, agent, phone):
        check_access(agent, "invoices")
        self._tool(agent, "open_invoices", phone=mask_phone(phone))
        return [(ref, i) for ref, i in self.invoices.items() if i["phone"] == phone and not i["paid"]]

    def create_payment_link(self, agent, kind, ref, amount):
        """The gateway page collects the card details. The clinic and its agents never see them."""
        check_access(agent, "invoices")
        link = f"https://pay.clinic.example/{secrets.token_urlsafe(6)}"
        self.payments[link] = {"kind": kind, "ref": ref, "amount": amount, "paid": False}
        if kind == "booking":
            self.bookings[ref]["link"] = link
        self._tool(agent, "create_payment_link", kind=kind, ref=ref, amount=amount)
        return link

    def payment_status(self, agent, link):
        check_access(agent, "invoices")
        self._api()
        paid = self.payments[link]["paid"]
        self._tool(agent, "payment_status", paid=paid)
        return paid

    def simulate_paid(self, link):
        """Stands in for the payment gateway's own webhook, which is the only thing that marks a payment as paid."""
        self.payments[link]["paid"] = True

    def confirm_booking(self, booking_id):
        """System rule: a booking is confirmed only when the gateway says the deposit is paid."""
        b = self.bookings[booking_id]
        if not self.payments.get(b.get("link"), {}).get("paid"):
            raise PermissionDenied("booking cannot be confirmed before the deposit is paid")
        b["status"] = "confirmed"
        self._tool("system", "confirm_booking", booking=booking_id)

    def close_invoice(self, ref):
        self.invoices[ref]["paid"] = True

    def cancel_pending(self, booking_id):
        b = self.bookings.get(booking_id)
        if b and b["status"] == "pending_deposit":
            b["status"] = "cancelled"
            self._tool("system", "cancel_pending", booking=booking_id)

    def bookings_of(self, agent, phone):
        """A patient's own upcoming bookings (never anyone else's)."""
        check_access(agent, "appointments")
        self._tool(agent, "bookings_of", phone=mask_phone(phone))
        return [
            (bid, b)
            for bid, b in self.bookings.items()
            if b["phone"] == phone and b["status"] in ("confirmed", "pending_deposit")
        ]

    def cancel_booking(self, agent, booking_id, refund):
        check_access(agent, "appointments")
        b = self.bookings[booking_id]
        b["status"] = "cancelled"
        link = b.get("link")
        if refund and link in self.payments:
            self.payments[link]["refunded"] = True
        self._tool(agent, "cancel_booking", booking=booking_id, refund=refund)
