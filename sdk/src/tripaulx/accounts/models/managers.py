"""Manager for e-mail based users (no username)."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.base_user import BaseUserManager
from django.db.models import QuerySet
from django.utils.translation import gettext as _

from .roles import Role


class UserManager(BaseUserManager):
    """Create users identified by their e-mail address.

    The e-mail is encrypted: look users up with :meth:`by_email`, which
    compares the blind index (case-insensitive), never the stored text.
    """

    use_in_migrations = True

    def by_email(self, email: str | None) -> QuerySet:
        """Return the users of this schema with ``email`` (zero or one)."""
        if not email:
            return self.none()
        return self.filter(email=email)

    def value_taken(self, name: str, value: Any, exclude_pk: Any = None) -> bool:
        """Whether another user of this schema holds ``value`` in ``name``.

        For personal fields with a unique blind index (the tax id): the
        comparison goes through the index, so it ignores formatting.
        """
        if value in (None, ""):
            return False
        found = self.filter(**{name: value})
        if exclude_pk is not None:
            found = found.exclude(pk=exclude_pk)
        return found.exists()

    def get_by_natural_key(self, username: str | None) -> Any:
        """Return the user whose e-mail is ``username`` (``authenticate``)."""
        return self.by_email(username).get()

    def _create_user(self, email: str, password: str | None, **extra: Any) -> Any:
        """Normalize the e-mail, hash the password and save the user."""
        if not email:
            raise ValueError(_("An e-mail address is required."))
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> Any:
        """Create a regular workspace member."""
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(
        self, email: str, password: str | None = None, **extra: Any
    ) -> Any:
        """Create a superuser: staff, verified e-mail and workspace owner."""
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        extra.setdefault("email_verified", True)
        extra.setdefault("role", Role.OWNER)
        if extra["is_staff"] is not True or extra["is_superuser"] is not True:
            raise ValueError(_("A superuser needs is_staff and is_superuser."))
        return self._create_user(email, password, **extra)
