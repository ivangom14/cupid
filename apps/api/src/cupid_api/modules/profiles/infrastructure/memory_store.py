"""Bounded in-process profile store for the development sandbox (not persistent)."""

import asyncio
import copy
from collections import OrderedDict
from uuid import UUID

from cupid_api.modules.profiles.domain.models import Profile

MAX_USERS = 100


class InMemoryProfileStore:
    def __init__(self, max_users: int = MAX_USERS) -> None:
        self._max_users = max_users
        self._profiles: OrderedDict[UUID, Profile] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, user_id: UUID) -> Profile | None:
        async with self._lock:
            profile = self._profiles.get(user_id)
            return copy.deepcopy(profile) if profile is not None else None

    async def save(self, user_id: UUID, profile: Profile) -> None:
        async with self._lock:
            is_new = user_id not in self._profiles
            self._profiles[user_id] = copy.deepcopy(profile)
            if is_new:
                while len(self._profiles) > self._max_users:
                    self._profiles.popitem(last=False)
