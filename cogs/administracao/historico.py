from utils import embed


def audit_page(entries, page):
    lines = []
    for date, admin, user, command, field, old, new in entries:
        target = f"<@{user}>" if user is not None else "Servidor"
        lines.append(
            f"**{date} UTC** • `{command}` por <@{admin}>\n{target} · {field} · {old or '—'} → **{new or '—'}**"
        )
    return embed(
        f"Histórico administrativo • Página {page}",
        "\n\n".join(lines) or "Sem registros nesta página.",
    )


def transactions_page(entries, page):
    lines = []
    for date, command, sender, target, item, amount in entries:
        origin = f"<@{sender}>" if sender else "Sistema"
        dest = f"<@{target}>" if target else "Sistema"
        lines.append(f"**{date} UTC** • `{command}`\n{origin} → {dest} · **{amount} × {item}**")
    return embed(
        f"Movimentações • Página {page}", "\n\n".join(lines) or "Sem movimentações nesta página."
    )
