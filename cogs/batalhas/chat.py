"""Comandos e mensagens curtas do combate solo no canal de teste."""

import discord

import config
from cogs.missoes.regras import RANKS
from cogs.tecnicas.catalog import BREATHS, CATEGORIES, DEMON_ARTS, technique_key
from game import GameError

from . import tatica
from .combat import MOVES, finisher, opponent, stunned, verify_move

# Só os comandos novos são registrados por Batalhas. Os demais já existem no RP.
BASIC = {
    "atacar": "atacar",
    "ataque": "atacar",
    "defender": "defender",
    "defesa": "defender",
    "desviar": "desviar",
    "esquivar": "desviar",
    "esquiva": "desviar",
    "recuperar": "recuperar",
    "finalizar": "finalizar",
}
ACTIONS = {
    **BASIC,
    "desvio": "desviar",
    "respirar": "recuperar",
    "descansar": "recuperar",
    "decapitar": "finalizar",
    "devorar": "finalizar",
    "fugir": "fugir",
}
COMBAT_TECHNIQUES = set(MOVES).union(
    *(
        CATEGORIES[group]
        for group in {*BREATHS.values(), *DEMON_ARTS, "ataques", "defesas", "desvios"}
    )
)


def enabled(guild, channel):
    return config.has_test_channel(guild) and channel == config.TEST_CHANNEL_ID


async def reply(ctx, text, *, file=None):
    # Identifica a rodada até quando várias pessoas lutam no mesmo canal.
    reference = (
        discord.MessageReference(
            message_id=ctx.message.id,
            channel_id=ctx.channel.id,
            guild_id=ctx.guild.id,
            fail_if_not_exists=False,
        )
        if ctx.bot_permissions.read_message_history
        else None
    )
    if file:
        try:
            return await ctx.send(text, reference=reference, mention_author=False, file=file)
        except discord.HTTPException as exc:
            # O Discord recusou o anexo. Não repetir envios com resultado incerto.
            if exc.status != 413 and exc.code not in (40005, 50013):
                raise
        finally:
            file.close()
    return await ctx.send(text, reference=reference, mention_author=False)


def recovery(state):
    return "descansar" if state["resource"] == "Energia" else "respirar"


def guard_hint(state, stance, member):
    """Indica apenas uma resposta que o jogador pode executar nesta rodada."""
    if stance not in tatica.GUARDS or tatica.level(state["quest"]) > 2:
        return None
    oni = state["resource"] == "Energia"
    if stance == tatica.BLOCK:
        choices = ("leque5", "foice4", "doma1") if oni else ("agua6", "agua8", "chama1")
        reason = "atravessar a guarda"
        required = "unblockable"
    else:
        choices = ("doma7", "gyutaro2", "swamp7") if oni else ("trovao2", "inseto2", "vento3")
        reason = "impedir a esquiva"
        required = "unavoidable"
    for name in choices:
        try:
            move = verify_move(state, name, member.id, set(), guild_id=member.guild.id)
        except GameError:
            continue
        if move.get(required) and move["cost"] < state["pool"]:
            return f"Use `!{name}` para {reason} • {move['cost']}K de {state['resource']}."
    if state["pool"] < state["capacity"]:
        return f"Aproveite para recuperar {state['resource']} com `!{recovery(state)}`."
    return "Use `!desviar` e espere uma abertura."


def action_for(state, key):
    if state["enemy_hp"] == 0:
        correct = finisher(state).lower()
        if key not in ("finalizar", correct):
            raise GameError(f"O adversário caiu. Use `!{correct}` para finalizar.")
    if key in ("descansar", "respirar") and key != recovery(state):
        raise GameError(f"Para recuperar {state['resource']}, use `!{recovery(state)}`.")
    if key in ACTIONS:
        return ACTIONS[key]
    if key not in MOVES:
        raise GameError("Essa técnica é só de RP. Veja os golpes disponíveis com `!golpes`.")
    return "tecnica"


def turn_text(state, member):
    enemy = opponent(state)
    quest = state.get("quest", {})
    title = RANKS.get(quest.get("key"), {}).get("title", quest.get("name", "Luta livre"))
    author = "" if member.mention in state["log"] else f"{member.mention}  ·  "
    if state["end"]:
        return f"{state['end']}  ·  {author}**{title}**\n{state['log']}\n`.missao` para voltar à central."

    stage = ""
    if quest and len(quest["stages"]) > 1:
        stage = f"  ·  Etapa {quest['stage'] + 1}/{len(quest['stages'])}"
    lines = [f"⚔️ **{title}**  ·  {author}Turno {state['turn']}{stage}"]
    if state["turn"] == 1 and state["enemy_hp"] and quest.get("category") == "rank":
        lines.append(RANKS[quest["key"]]["goal"])
    if state["turn"] > 1 or state["enemy_hp"] == 0 or quest.get("stage", 0) > 0:
        log = state["log"].removesuffix(f" Use **{finisher(state)}** para finalizar.")
        lines.append(log)
    lines.append(
        f"❤️ Você **{state['hp']}K**  ·  {state['resource']} **{state['pool']}K**  ·  "
        f"{enemy['name']} **{state['enemy_hp']}K**"
    )
    if state["enemy_hp"] == 0:
        lines.append(f"🏆 Finalize com `!{finisher(state).lower()}`.")
        return "\n".join(lines)

    if state["turn"] == 1 and enemy.get("effects"):
        lines.append(enemy["effects"])
    if quest.get("category") == "semanal":
        lines.append(f"Escola • {quest['school'] or 'livre até a primeira técnica'}")
    if stunned(state):
        lines.append("Use `!descansar` para recuperar Energia.")
    else:
        if stance := tatica.plan(state, member.guild.id):
            counter = guard_hint(state, stance, member)
            lines.append(f"👁️ {tatica.hint(state, stance, counter=counter)}")
        elif state["turn"] == 1:
            lines.append(f"Dano base do inimigo • {enemy['attack']}K")
        if state["turn"] == 1:
            lines.append("Digite uma ação ou o comando da técnica no chat.")
        actions = ["atacar", "desviar"]
        if not quest or state["enemy"] not in ("oni5", "oni6"):
            actions.append("defender")
        if state["pool"] < state["capacity"]:
            actions.append(recovery(state))
        actions.extend(["golpes", "fugir"])
        lines.append("  ".join(f"`!{a}`" for a in actions))
    return "\n".join(lines)


def move_list(state, member, roles, moves, query):
    if state["enemy_hp"] == 0:
        return f"Use `!{finisher(state).lower()}` para finalizar."
    if stunned(state):
        return "Sem energia. Use `!descansar` para voltar à luta."
    needle = technique_key(query)
    available = {}
    for name, move in moves.items():
        if needle not in ("", "todos") and needle not in name:
            continue
        try:
            verify_move(state, name, member.id, roles, moves, guild_id=member.guild.id)
        except GameError:
            continue
        available[name] = move
    header = f"🥋 {member.mention}  ·  {state['resource']} **{state['pool']}K**  ·  Consulta sem gastar turno"
    if not available:
        return f"{header}\nNenhum golpe disponível nesse filtro. Tente `!golpes`."
    if needle and len(available) > 12:
        return header + "\n" + " ".join(f"`!{name}`" for name in available)
    names = list(available)
    if not needle:
        examples = (
            ("soco", "chute", "foice3", "leque5", "soryuu5")
            if state["resource"] == "Energia"
            else ("soco", "espada", "agua1", "agua6", "agua8")
        )
        names = [n for n in examples if n in available] or names[:5]
    lines = [header]
    for name in names:
        move = available[name]
        lines.append(f"`!{name}`  ·  {move['damage']}K de dano base  ·  custo {move['cost']}K")
    lines.append("Digite o golpe no chat. Filtre com `!golpes agua` ou veja `!golpes todos`.")
    return "\n".join(lines)
