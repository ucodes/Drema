from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user
from app.db import get_session
from app.models import Child, Membership, User
from app.services.accounts import get_membership
from app.services.subscription import is_premium_child


class Access:
    def __init__(self, user: User, child: Child, membership: Membership, session: AsyncSession):
        self.user = user
        self.child = child
        self.membership = membership
        self.session = session

    @property
    def is_creator(self) -> bool:
        return self.membership.role == "creator"

    async def require_premium(self) -> None:
        if not await is_premium_child(self.session, self.child):
            raise HTTPException(status_code=402, detail={"code": "premium_required",
                                                         "message": "Доступно по подписке"})


async def child_access(child_id: int, user: User = Depends(current_user),
                       session: AsyncSession = Depends(get_session, scope="function")) -> Access:
    m = await get_membership(session, child_id, user.id)
    if m is None:
        raise HTTPException(status_code=404, detail="Дневник не найден")
    child = await session.get(Child, child_id)
    return Access(user, child, m, session)
