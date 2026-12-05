"""The public facts of a business: the one source of the site's identity.

Footer, contact page, JSON-LD and llms.txt all read the same
:class:`PublicFacts`, so an address or a phone changes in one place. Register
it with the site (``register("*", facts=PublicFacts(...))``) or return it from
a callable that reads the database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PostalAddress:
    """A public address (schema.org ``PostalAddress``)."""

    street: str
    locality: str = ""  # neighbourhood
    city: str = ""
    region: str = ""  # state
    postal_code: str = ""
    country: str = "BR"

    @property
    def line(self) -> str:
        """Return the address in one line."""
        parts = (self.street, self.locality, self.city, self.region, self.postal_code)
        return ", ".join(part for part in parts if part)

    def as_schema(self) -> dict[str, Any]:
        """Return the schema.org ``PostalAddress`` block."""
        return {
            "@type": "PostalAddress",
            "streetAddress": self.street,
            "addressLocality": self.city or self.locality,
            "addressRegion": self.region,
            "postalCode": self.postal_code,
            "addressCountry": self.country,
        }


@dataclass(frozen=True)
class Phone:
    """A public phone number, from its digits with the country code."""

    digits: str  # "5571999998888"

    @property
    def e164(self) -> str:
        """Return ``+5571999998888`` (for ``tel:`` links)."""
        return f"+{self.digits}"

    @property
    def display(self) -> str:
        """Return ``+55 (71) 99999-8888`` for Brazil, E.164 elsewhere."""
        country, area, local = self._parts()
        return f"+{country} ({area}) {local[:-4]}-{local[-4:]}" if area else self.e164

    @property
    def schema(self) -> str:
        """Return ``+55-71-99999-8888`` for JSON-LD ``telephone``."""
        country, area, local = self._parts()
        return f"+{country}-{area}-{local[:-4]}-{local[-4:]}" if area else self.e164

    @property
    def whatsapp(self) -> str:
        """Return the ``https://wa.me/`` link of the number."""
        return f"https://wa.me/{self.digits}"

    def _parts(self) -> tuple[str, str, str]:
        """Split a Brazilian number (12 or 13 digits) into country, area, local."""
        d = self.digits
        if d.startswith("55") and len(d) in (12, 13):
            return d[:2], d[2:4], d[4:]
        return d, "", ""


@dataclass(frozen=True)
class OpeningHours:
    """One opening interval (schema.org ``OpeningHoursSpecification``)."""

    days: tuple[str, ...]  # ("Monday", "Tuesday")
    opens: str  # "09:00"
    closes: str  # "18:00"


@dataclass(frozen=True)
class PublicFacts:
    """What the business chose to publish about itself."""

    name: str
    url: str
    legal_name: str = ""
    tax_id: str = ""
    description: str = ""
    logo: str = ""  # absolute URL
    email: str = ""
    phone: Phone | None = None
    address: PostalAddress | None = None
    same_as: tuple[str, ...] = field(default_factory=tuple)  # social profiles
    founding_year: int | None = None
    area_served: str = ""
    hours: tuple[OpeningHours, ...] = field(default_factory=tuple)
