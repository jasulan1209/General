from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from functools import wraps
from typing import Any

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.database.models import (
    AdminRole, AdminStaff, BillingRecord, Chat, Message,
    Punishment, PunishmentType, SpamReport, Ticket,
    TicketMessage, TicketStatus, User, UserStatus,
)
from app.database.session import async_session_factory
from config import settings

app = FastAPI(title="IncognitoBot Admin", docs_url=None, redoc_url=None)

BASE_DIR   = os.path.dirname(__file__)
templates  = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

_ROLE_LEVEL = {
    AdminRole.owner.value:      4,
    AdminRole.admin.value:      3,
    AdminRole.senior_mod.value: 2,
    AdminRole.mod.value:        1,
}

# ── Auth ──────────────────────────────────────────────────────────────────────

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

_SESSIONS: dict[str, dict] = {}  # token_hash → {user_id, role, expires}


async def get_db() -> AsyncSession:
    async with async_session_factory() as session:
        yield session


async def require_auth(
    request: Request,
    session: AsyncSession = Depends(get_db),
    admin_token: str | None = Cookie(default=None),
):
    if not admin_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    h = _hash_token(admin_token)
    sess = _SESSIONS.get(h)
    if not sess:
        raise HTTPException(status_code=401, detail="Session expired")
    return sess


def require_role(min_role: str):
    def decorator(fn):
        @wraps(fn)
        async def wrapper(*args, auth=Depends(require_auth), **kwargs):
            if _ROLE_LEVEL.get(auth["role"], 0) < _ROLE_LEVEL.get(min_role, 0):
                raise HTTPException(status_code=403, detail="Insufficient role")
            return await fn(*args, auth=auth, **kwargs)
        return wrapper
    return decorator


# ── Login ─────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    return RedirectResponse("/admin/dashboard")


@app.get("/admin/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/admin/login")
async def login(request: Request, session: AsyncSession = Depends(get_db)):
    form = await request.form()
    tg_id    = int(form.get("telegram_id", 0))
    password = str(form.get("password", ""))

    result = await session.execute(
        select(AdminStaff).join(User, AdminStaff.user_id == User.id)
        .where(User.telegram_id == tg_id, AdminStaff.is_active == True)
    )
    staff = result.scalar_one_or_none()
    if not staff:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Нет доступа"})

    # In production replace with proper password hash check
    expected = hashlib.sha256(f"{tg_id}{settings.admin_secret_key}".encode()).hexdigest()[:16]
    if password != expected:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Неверный пароль"})

    import secrets
    token = secrets.token_hex(32)
    _SESSIONS[_hash_token(token)] = {"user_id": staff.user_id, "role": staff.role, "tg_id": tg_id}

    resp = RedirectResponse("/admin/dashboard", status_code=302)
    resp.set_cookie("admin_token", token, httponly=True, max_age=86400)
    return resp


@app.get("/admin/logout")
async def logout(admin_token: str | None = Cookie(default=None)):
    if admin_token:
        _SESSIONS.pop(_hash_token(admin_token), None)
    resp = RedirectResponse("/admin/login", status_code=302)
    resp.delete_cookie("admin_token")
    return resp


# ── Dashboard ─────────────────────────────────────────────────────────────────

@app.get("/admin/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    total_users   = (await session.execute(select(func.count(User.id)))).scalar()
    online_users  = (await session.execute(select(func.count(User.id)).where(User.status.in_(["searching","chatting"])))).scalar()
    total_chats   = (await session.execute(select(func.count(Chat.id)))).scalar()
    active_chats  = (await session.execute(select(func.count(Chat.id)).where(Chat.closed_at == None))).scalar()
    total_msgs    = (await session.execute(select(func.count(Message.id)))).scalar()
    open_tickets  = (await session.execute(select(func.count(Ticket.id)).where(Ticket.status == "open"))).scalar()
    spam_reports  = (await session.execute(select(func.count(SpamReport.id)).where(SpamReport.resolved == False))).scalar()
    premium_users = (await session.execute(select(func.count(User.id)).where(User.is_premium == True))).scalar()

    return templates.TemplateResponse("dashboard.html", {
        "request": request, "auth": auth,
        "stats": {
            "total_users": total_users, "online_users": online_users,
            "total_chats": total_chats, "active_chats": active_chats,
            "total_msgs": total_msgs, "open_tickets": open_tickets,
            "spam_reports": spam_reports, "premium_users": premium_users,
        }
    })


# ── Users ─────────────────────────────────────────────────────────────────────

@app.get("/admin/users", response_class=HTMLResponse)
async def users_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
    page: int = 1, search: str = "",
):
    limit = 30
    offset = (page - 1) * limit
    query = select(User).order_by(desc(User.created_at))
    if search:
        query = query.where(
            User.nickname.ilike(f"%{search}%") |
            User.internal_id.ilike(f"%{search}%")
        )
    total   = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar()
    results = (await session.execute(query.limit(limit).offset(offset))).scalars().all()

    return templates.TemplateResponse("users.html", {
        "request": request, "auth": auth,
        "users": results, "page": page, "total": total,
        "pages": (total + limit - 1) // limit, "search": search,
    })


@app.get("/admin/users/{user_id}", response_class=HTMLResponse)
async def user_detail(
    request: Request, user_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404)

    punishments = (await session.execute(
        select(Punishment).where(Punishment.user_id == user_id).order_by(desc(Punishment.created_at)).limit(20)
    )).scalars().all()

    chats = (await session.execute(
        select(Chat).where((Chat.user1_id == user_id) | (Chat.user2_id == user_id))
        .order_by(desc(Chat.started_at)).limit(20)
    )).scalars().all()

    tickets = (await session.execute(
        select(Ticket).where(Ticket.user_id == user_id).order_by(desc(Ticket.created_at)).limit(10)
    )).scalars().all()

    billing = (await session.execute(
        select(BillingRecord).where(BillingRecord.user_id == user_id).order_by(desc(BillingRecord.created_at)).limit(10)
    )).scalars().all()

    return templates.TemplateResponse("user_detail.html", {
        "request": request, "auth": auth,
        "user": user, "punishments": punishments,
        "chats": chats, "tickets": tickets, "billing": billing,
    })


# ── Punishments ───────────────────────────────────────────────────────────────

@app.post("/admin/users/{user_id}/ban")
async def ban_user(
    user_id: int, request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 1:
        raise HTTPException(403)

    form   = await request.form()
    reason = str(form.get("reason", "нарушение правил"))

    await session.execute(
        update(User).where(User.id == user_id).values(
            is_banned=True, ban_reason=reason, status=UserStatus.banned.value
        )
    )
    session.add(Punishment(
        user_id=user_id, admin_id=auth["user_id"],
        type=PunishmentType.ban.value, reason=reason, is_active=True,
    ))
    await session.commit()
    return RedirectResponse(f"/admin/users/{user_id}", status_code=302)


@app.post("/admin/users/{user_id}/unban")
async def unban_user(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 1:
        raise HTTPException(403)

    await session.execute(
        update(User).where(User.id == user_id).values(
            is_banned=False, ban_reason=None, status=UserStatus.idle.value
        )
    )
    await session.execute(
        update(Punishment).where(Punishment.user_id == user_id, Punishment.type == "ban")
        .values(is_active=False)
    )
    session.add(Punishment(
        user_id=user_id, admin_id=auth["user_id"],
        type=PunishmentType.unban.value, is_active=False,
    ))
    await session.commit()
    return RedirectResponse(f"/admin/users/{user_id}", status_code=302)


@app.post("/admin/users/{user_id}/mute")
async def mute_user(
    user_id: int, request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    from datetime import timedelta
    form     = await request.form()
    minutes  = int(form.get("minutes", 60))
    reason   = str(form.get("reason", "спам"))
    until    = datetime.now(timezone.utc) + timedelta(minutes=minutes)

    await session.execute(
        update(User).where(User.id == user_id).values(muted_until=until)
    )
    session.add(Punishment(
        user_id=user_id, admin_id=auth["user_id"],
        type=PunishmentType.mute.value, reason=reason,
        expires_at=until, is_active=True,
    ))
    await session.commit()
    return RedirectResponse(f"/admin/users/{user_id}", status_code=302)


# ── Chats ─────────────────────────────────────────────────────────────────────

@app.get("/admin/chats", response_class=HTMLResponse)
async def chats_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
    page: int = 1,
):
    limit  = 30
    offset = (page - 1) * limit
    total  = (await session.execute(select(func.count(Chat.id)))).scalar()
    chats  = (await session.execute(
        select(Chat).order_by(desc(Chat.started_at)).limit(limit).offset(offset)
    )).scalars().all()

    return templates.TemplateResponse("chats.html", {
        "request": request, "auth": auth,
        "chats": chats, "page": page,
        "pages": (total + limit - 1) // limit, "total": total,
    })


@app.get("/admin/chats/{chat_id}", response_class=HTMLResponse)
async def chat_detail(
    request: Request, chat_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    chat = (await session.execute(select(Chat).where(Chat.id == chat_id))).scalar_one_or_none()
    if not chat:
        raise HTTPException(404)

    messages = (await session.execute(
        select(Message).where(Message.chat_id == chat_id).order_by(Message.created_at)
    )).scalars().all()

    user1 = (await session.execute(select(User).where(User.id == chat.user1_id))).scalar_one_or_none()
    user2 = (await session.execute(select(User).where(User.id == chat.user2_id))).scalar_one_or_none()

    return templates.TemplateResponse("chat_detail.html", {
        "request": request, "auth": auth,
        "chat": chat, "messages": messages,
        "user1": user1, "user2": user2,
    })


@app.post("/admin/chats/delete-empty")
async def delete_empty_chats(
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 3:
        raise HTTPException(403)

    result = await session.execute(select(Chat).where(Chat.is_empty == True, Chat.closed_at != None))
    chats  = result.scalars().all()
    count  = len(chats)
    for chat in chats:
        await session.delete(chat)
    await session.commit()
    return JSONResponse({"deleted": count})


# ── Tickets ───────────────────────────────────────────────────────────────────

@app.get("/admin/tickets", response_class=HTMLResponse)
async def tickets_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
    status: str = "open",
):
    tickets = (await session.execute(
        select(Ticket).where(Ticket.status == status).order_by(desc(Ticket.created_at)).limit(50)
    )).scalars().all()

    return templates.TemplateResponse("tickets.html", {
        "request": request, "auth": auth,
        "tickets": tickets, "status_filter": status,
    })


@app.get("/admin/tickets/{ticket_id}", response_class=HTMLResponse)
async def ticket_detail(
    request: Request, ticket_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    ticket = (await session.execute(select(Ticket).where(Ticket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise HTTPException(404)

    msgs = (await session.execute(
        select(TicketMessage).where(TicketMessage.ticket_id == ticket_id).order_by(TicketMessage.created_at)
    )).scalars().all()

    return templates.TemplateResponse("ticket_detail.html", {
        "request": request, "auth": auth, "ticket": ticket, "messages": msgs,
    })


@app.post("/admin/tickets/{ticket_id}/reply")
async def ticket_reply(
    ticket_id: int, request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    form    = await request.form()
    content = str(form.get("content", "")).strip()
    if not content:
        raise HTTPException(400)

    session.add(TicketMessage(
        ticket_id=ticket_id, sender_id=auth["user_id"],
        content=content, is_staff=True,
    ))
    await session.execute(
        update(Ticket).where(Ticket.id == ticket_id)
        .values(status=TicketStatus.in_progress.value)
    )
    await session.commit()
    return RedirectResponse(f"/admin/tickets/{ticket_id}", status_code=302)


@app.post("/admin/tickets/{ticket_id}/close")
async def ticket_close(
    ticket_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    await session.execute(
        update(Ticket).where(Ticket.id == ticket_id)
        .values(status=TicketStatus.closed.value, closed_at=datetime.now(timezone.utc))
    )
    await session.commit()
    return RedirectResponse("/admin/tickets", status_code=302)


# ── Spam Reports ──────────────────────────────────────────────────────────────

@app.get("/admin/spam", response_class=HTMLResponse)
async def spam_reports(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    reports = (await session.execute(
        select(SpamReport).where(SpamReport.resolved == False)
        .order_by(desc(SpamReport.created_at)).limit(100)
    )).scalars().all()

    return templates.TemplateResponse("spam.html", {
        "request": request, "auth": auth, "reports": reports,
    })


@app.post("/admin/spam/{report_id}/resolve")
async def resolve_spam(
    report_id: int,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    await session.execute(
        update(SpamReport).where(SpamReport.id == report_id).values(resolved=True)
    )
    await session.commit()
    return RedirectResponse("/admin/spam", status_code=302)


# ── Staff management ──────────────────────────────────────────────────────────

@app.get("/admin/staff", response_class=HTMLResponse)
async def staff_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 3:
        raise HTTPException(403)

    staff = (await session.execute(
        select(AdminStaff).where(AdminStaff.is_active == True)
    )).scalars().all()

    return templates.TemplateResponse("staff.html", {
        "request": request, "auth": auth, "staff": staff,
    })


@app.post("/admin/staff/add")
async def add_staff(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 4:
        raise HTTPException(403, "Only owner can add staff")

    form    = await request.form()
    tg_id   = int(form.get("telegram_id", 0))
    role    = str(form.get("role", AdminRole.mod.value))

    user = (await session.execute(select(User).where(User.telegram_id == tg_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")

    existing = (await session.execute(select(AdminStaff).where(AdminStaff.user_id == user.id))).scalar_one_or_none()
    if existing:
        existing.role      = role
        existing.is_active = True
    else:
        session.add(AdminStaff(user_id=user.id, role=role, granted_by=auth["user_id"]))

    await session.commit()
    return RedirectResponse("/admin/staff", status_code=302)


# ── Billing ───────────────────────────────────────────────────────────────────

@app.get("/admin/billing", response_class=HTMLResponse)
async def billing_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    auth: dict = Depends(require_auth),
):
    if _ROLE_LEVEL.get(auth["role"], 0) < 3:
        raise HTTPException(403)

    records = (await session.execute(
        select(BillingRecord).order_by(desc(BillingRecord.created_at)).limit(100)
    )).scalars().all()

    total_revenue = (await session.execute(
        select(func.sum(BillingRecord.amount)).where(BillingRecord.status == "completed")
    )).scalar() or 0

    return templates.TemplateResponse("billing.html", {
        "request": request, "auth": auth,
        "records": records, "total_revenue": total_revenue,
    })
