"""Telas da central. Cada interação substitui a mesma mensagem."""

import random
import time

import discord

import config
from cogs.batalhas.combat import FIGHT
from game import GameError
from utils import embed, role_ids

from .bosses import TABLES, TIERS, hunt_card
from .catalogo import DIFFICULTIES, FILTERS, MINIS, catalog, faction, recommended, suggested_ranks
from .contratos import CONTRACTS, SEALS, WORLD, check_contract, world_progress
from .regras import RANKS, RULES, destinations, rank_stages
from .treinos import training_info

AMBER = 0xE89A45
RED = 0xBF414C
PRIMARY = discord.ButtonStyle.primary
DANGER = discord.ButtonStyle.danger
SUCCESS = discord.ButtonStyle.success
PER_PAGE = 3


def field(card, label, text):
    card.add_field(name=label, value=text, inline=False)


def home(menu, member, data, activity, picks):
    roles = role_ids(member)
    rank = " / ".join(RANKS[k]["name"] for k in suggested_ranks(member))
    side = faction(roles)
    if rank:
        side += f" • {rank}"
    if menu.test:
        side += "\nTodas as rotas liberadas no teste."
    card = embed("🌙 Central de missões", f"**Personagem**  •  {member.mention}", AMBER)
    field(card, "⚔️ Missão ativa", activity or "Nenhuma missão em andamento.")
    card.add_field(name="⭐ Nível local", value=str(data["nivel"]))
    card.add_field(name="⛩️ Afiliação", value=side)
    total = data["concluidas"]
    field(
        card,
        "🎖️ Missões concluídas",
        f"**{total}**  •  faltam **{25 - total % 25}** para o próximo marco\n"
        f"🪙 {data['tokens']} tokens  •  📜 {data['pergaminhos']} pergaminhos  •  {data['corpos']} corpos",
    )
    if picks:
        first = picks[0]
        tip = f"**{first.title}**  •  {first.requirement}\n{first.goal}"
    elif activity:
        tip = "Continue sua atividade pelo botão **Missão ativa**."
    else:
        tip = "Abra **Procurar missões** para conferir os requisitos e intervalos."
    field(card, "✨ Recomendação", tip)
    menu.button("📋 Procurar missões", "catalogo", 0, style=PRIMARY)
    menu.button("⚔️ Missão ativa", "ativa", 0)
    menu.button("⭐ Recomendadas", "filtro:recomendadas", 0)
    menu.button("📅 Diárias", "filtro:diaria", 0)
    menu.button("👹 Bosses", "boss", 0, style=PRIMARY)
    menu.button("📜 Histórico", "historico", 1)
    menu.button("📌 Mural", "mural", 1, style=PRIMARY)
    menu.button("🥋 Treinos", "treinos", 1)
    menu.button("📖 Wiki de missões", "wiki", 1)
    menu.button("✖️ Fechar", "fechar", 1)
    return card


def listing(menu, entries, picks, data, seals):
    selected = menu.filter
    if selected == "recomendadas":
        visible = picks
    elif selected == "mundial":
        visible = [m for m in entries if m.receipt and m.receipt not in seals and not m.blocked]
    else:
        visible = [m for m in entries if selected == "todas" or selected in m.filters]
        visible.sort(key=lambda m: (bool(m.blocked), -m.difficulty))
    pages = max(1, (len(visible) + PER_PAGE - 1) // PER_PAGE)
    menu.index = min(pages, max(menu.index, 1))
    first = (menu.index - 1) * PER_PAGE
    items = visible[first : first + PER_PAGE]
    card = embed(
        "📋 Missões disponíveis",
        f"**Nv. {data['nivel']}**  •  {FILTERS[selected]}  •  {len(visible)} no catálogo\n"
        f"Página **{menu.index}/{pages}**  ·  Selecione uma missão para ver os detalhes.",
        AMBER,
    )
    if selected == "recomendadas":
        card.description += "\nSó opções disponíveis aqui, priorizando seu posto e sua afiliação."
    if not items:
        field(
            card,
            "Nenhuma opção disponível",
            "Confira sua atividade e os requisitos em **Todas as missões**.",
        )
    for m in items:
        text = (
            f"**{m.requirement}**  ·  {m.goal}\n"
            f"`{m.stars}` {DIFFICULTIES[m.difficulty - 1]}  •  🎁 {m.reward}"
        )
        if m.blocked:
            text += f"\n🔒 {m.blocked}"
        field(card, f"{m.emoji} {m.title}", text)
    filters = []
    for key, label in FILTERS.items():
        if not menu.test and key in ("contratos", "mundial"):
            continue
        emoji, title = label.split(" ", 1)
        filters.append(
            discord.SelectOption(label=title, emoji=emoji, value=key, default=key == selected)
        )
    filters.append(discord.SelectOption(label="Caças narradas", emoji="👹", value="boss"))
    menu.select("Filtrar missões", filters, "filtro:", 0)
    if items:
        menu.select(
            "Escolha uma missão para ver os detalhes",
            [
                discord.SelectOption(
                    label=m.title,
                    emoji=m.emoji,
                    value=m.key,
                    description=f"{m.requirement} • {m.stars} • {m.reward}"[:100],
                )
                for m in items
            ],
            "detalhe:",
            1,
        )
    menu.button("⬅️ Anterior", "prev", 2, disabled=menu.index == 1)
    menu.button("➡️ Próxima", "next", 2, disabled=menu.index == pages)
    menu.button("⭐ Recomendadas", "filtro:recomendadas", 2, disabled=selected == "recomendadas")
    if selected in ("mini", "mundial"):
        menu.button("👹 Chefes", "boss", 2)
    menu.button("🏠 Início", "inicio", 2)
    return card


def detail(menu, entries):
    m = next((item for item in entries if item.key == menu.key), None)
    if not m:
        raise GameError("Essa rota mudou. Atualize o catálogo e escolha outra missão.")
    card = embed(f"{m.emoji} {m.title}", m.goal, AMBER)
    field(card, m.requirement, f"`{m.stars}`  {DIFFICULTIES[m.difficulty - 1]}")
    if m.key in RANKS:
        route = RANKS[m.key]
        stages = rank_stages(m.key, FIGHT["enemies"] | RULES["npcs"])
        for n, stage in enumerate(stages, 1):
            stats = f"Vida **{stage['hp']}K**  •  Dano base **{stage['attack']}K**"
            if stage["effects"]:
                stats += "\n" + stage["effects"]
            field(card, f"{n}  •  {stage['name']}", stats)
        note = "Finalize com **Devorar**." if route["oni"] else "Finalize com **Decapitar**."
        if not menu.test:
            note += f" Intervalo de {40 if route['oni'] else 20} min após a vitória."
    elif m.key in CONTRACTS:
        note = (
            "Acerte pelo menos duas das três decisões para ganhar o selo no mural. "
            "Complete neste painel. Ele expira após 5 min de inatividade."
        )
    elif "semanal" in m.filters:
        note = "Duas etapas com uma escola. Os adversários são sorteados ao aceitar."
        if not menu.test:
            note += " Vitória libera nova tentativa em 7 dias. Fuga bloqueia por 3 dias."
    else:
        note = "O adversário é sorteado ao aceitar."
        if not menu.test:
            note += " Intervalo de 24 h após a vitória."
    field(card, "🎁 " + m.reward, note)
    if config.has_test_channel(menu.guild_id) and m.key not in CONTRACTS:
        field(
            card,
            "💬 Combate pelo chat",
            "Depois de aceitar, envie uma ação por mensagem. Use `!atacar`, `!desviar` ou uma técnica como `!agua6`. Consulte `!golpes` sem gastar turno.",
        )
    if m.blocked:
        field(card, "🔒 Indisponível", m.blocked)
    target = "jogar" if m.key in CONTRACTS else "start:" + m.key
    menu.button("✅ Aceitar missão", target, 0, style=SUCCESS, disabled=bool(m.blocked))
    menu.button("↩️ Voltar", "voltar", 0)
    menu.button("🏠 Início", "inicio", 0)
    return card


def board(menu, data, wins):
    card = embed("📌 Mural de missões", "Acompanhe suas metas e escolha o próximo desafio.", AMBER)
    total = data["concluidas"]
    field(
        card,
        f"🎖️ Marco de {(total // 25 + 1) * 25} missões",
        f"**{total % 25}/25**  •  +50K nos atributos e 2 rolls all, 1 de prodígio.",
    )
    field(
        card,
        "🌘 Semanal",
        f"{menu.remaining(data, 'semanal')}  •  {data['tokens']} tokens em carteira",
    )
    if menu.test:
        completed = sum(("contrato", c.title) in wins for c in CONTRACTS.values())
        field(
            card,
            f"📜 Selos de contratos  •  {completed}/{len(CONTRACTS)}",
            "Sem custo ou prêmio de rank. Escolha uma história abaixo.",
        )
        for key, c in CONTRACTS.items():
            count = wins.get(("contrato", c.title), 0)
            field(card, f"{c.emoji} {c.kind}  ·  {c.title}", f"{'✅ ' if count else ''}{c.goal}")
            menu.button(f"{c.emoji} {c.kind}", "detalhe:" + key, 0, style=PRIMARY)
    menu.button("🎖️ Rank", "filtro:rank", 1)
    menu.button("🌘 Semanal", "filtro:semanal", 1)
    menu.button("📜 Loja", "loja", 1)
    menu.button("🏠 Início", "inicio", 1)
    return card


async def story(menu, db, now):
    if not menu.test or menu.key not in CONTRACTS:
        raise GameError("Esses contratos estão disponíveis apenas em teste.")
    await check_contract(db, menu.owner)
    contract = CONTRACTS[menu.key]
    step = len(menu.answers)
    score = sum(menu.answers)
    card = embed(f"{contract.emoji} {contract.title}", contract.goal, AMBER)
    if step:
        field(
            card,
            "✅ Boa escolha" if menu.answers[-1] else "❌ Pista perdida",
            contract.scenes[step - 1].clue,
        )
    if step == len(contract.scenes):
        won = score >= 2
        result = "Vitória" if won else "Falha"
        text = (
            contract.ending if won else "O tempo se esgotou. Volte ao mural para tentar outra vez."
        )
        field(card, f"{result}  •  {score}/{step} acertos", text)
        await db.record_activity(
            menu.owner, now, "contrato", contract.title, result, f"{score}/{step} acertos. {text}"
        )
        menu.button("📌 Mural", "mural", 0, style=PRIMARY)
        menu.button("🌍 Chefe mundial", "mundial", 0)
    else:
        scene = contract.scenes[step]
        field(card, f"Decisão {step + 1}/{len(contract.scenes)}  •  {score} acertos", scene.prompt)
        options = [(scene.right, "acerto"), (scene.wrong, "erro")]
        random.shuffle(options)
        for icon, (text, action) in zip(("1️⃣", "2️⃣"), options, strict=True):
            menu.button(f"{icon} {text}", action, 0, style=PRIMARY)
        menu.button("✖️ Sair do contrato", "mural", 1)
    return card


def wiki(menu):
    card = embed("📖 Wiki de missões", "Escolha a atividade pelos botões abaixo.", AMBER)
    field(
        card,
        "🎖️ Rank e mini-bosses",
        "Seu cargo define o posto. Mini-bosses são rotas com um inimigo especial. "
        "Vença a última etapa para receber o crédito e rolar o d100. 96+ dá um Pergaminho Místico.",
    )
    field(
        card,
        "⚔️ Como concluir",
        "Zere a vida do inimigo e finalize com **Decapitar** ou **Devorar**. "
        "Use `!missao retomar` no canal da luta para rever o turno.",
    )
    if config.has_test_channel(menu.guild_id):
        field(
            card,
            "👁️ Rank e diária  •  Combate automático",
            "Digite `!atacar`, `!defender`, `!desviar` ou uma técnica no chat. Veja as opções com `!golpes`. "
            "O adversário decide antes da sua jogada. Desvie de golpes retos ou verticais. "
            "Defenda quando ele girar e ataque quando ele fingir um avanço. "
            "Se ele esperar seu golpe, recupere recurso ou use uma técnica que atravesse a reação. "
            "Repetir a mesma ação ajuda o inimigo a prever você.",
        )
    field(
        card,
        "🌘 Semanal  •  Nv. 15",
        "Duas etapas, uma escola. Ganhe tokens e troque 5 por um pergaminho na loja.",
    )
    field(
        card,
        "👹 Caça narrada  •  Nv. 20",
        "O narrador sorteia dois chefes. O líder paga a invocação. Combine antes de começar.",
    )
    if menu.test:
        field(
            card,
            "📌 Mural",
            "Jogue contratos de três decisões. Cada primeira vitória da semana em uma rota de rank ou contrato quebra um selo do chefe mundial.",
        )
    for i, (label, target) in enumerate(
        (
            ("🎖️ Rank", "filtro:rank"),
            ("🌘 Semanal", "filtro:semanal"),
            ("📅 Diárias", "filtro:diaria"),
            ("👹 Bosses", "boss"),
            ("📜 Loja", "loja"),
            ("📌 Mural", "mural"),
            ("🥋 Treinos", "treinos"),
            ("🧧 Eventos", "eventos"),
            ("🏠 Início", "inicio"),
        )
    ):
        menu.button(label, target, i // 5)
    return card


def world(menu, contributions, end):
    broken = len(contributions)
    mine = sum(uid == menu.owner for uid, _, _ in contributions)
    players = len({uid for uid, _, _ in contributions})
    card = embed(
        f"🌍 {WORLD}",
        "A vila precisa romper os doze selos de gelo antes da próxima segunda-feira.",
        RED,
    )
    field(
        card,
        "🏆 Chefe derrotado" if broken == SEALS else "❄️ Barreira de gelo",
        f"`{'◆' * broken}{'◇' * (SEALS - broken)}`  **{broken}/{SEALS}** selos rompidos\n"
        f"{players} participantes  •  Sua contribuição **{mine}**",
    )
    field(
        card,
        "Como participar",
        "A primeira vitória de cada jogador em cada missão de rank ou contrato quebra um selo. Repetir a mesma rota não soma. Desafio coletivo sem prêmio de ficha.",
    )
    field(card, "Próximo ciclo", f"<t:{end}:F>  ·  <t:{end}:R>")
    menu.button("⚔️ Romper selos", "filtro:mundial", 0, style=PRIMARY, disabled=broken == SEALS)
    menu.button("🔄 Atualizar", "mundial", 0)
    menu.button("↩️ Voltar", "boss", 0)
    return card


def bosses(menu, entries, wins, table, hunt, contributions):
    minis = sum(m.key in MINIS and not m.blocked for m in entries)
    defeated = sum(("boss", boss["name"]) in wins for boss in table)
    card = embed(
        "👹 Chefes da noite", "Escolha uma rota especial ou acompanhe uma caça narrada.", RED
    )
    field(card, "👺 Mini-bosses", f"**{minis}** rotas disponíveis agora")
    field(
        card,
        "👹 Bosses",
        f"**{len(table)}** chefes no sorteio  •  "
        + ("Caça aberta neste canal" if hunt else "Sem caça neste canal"),
    )
    status = "Eventos anunciados pela equipe"
    if menu.test:
        status = f"{WORLD}  •  " + (
            "Derrotada"
            if len(contributions) == SEALS
            else f"{len(contributions)}/{SEALS} selos rompidos"
        )
    field(card, "🌍 Chefe mundial", status)
    field(card, "🏆 Chefes derrotados", f"**{defeated}/{len(table)}** do catálogo da sua afiliação")
    menu.button("👺 Mini-bosses", "filtro:mini", 0, style=PRIMARY)
    menu.button("👹 Bosses", "caca", 0, style=DANGER)
    menu.button("🌍 Mundial", "mundial" if menu.test else "eventos", 0)
    menu.button("📖 Registro", "registro", 0)
    menu.button("↩️ Voltar", "inicio", 0)
    return card


def records(menu, wins):
    card = embed("🏆 Registro de chefes", "Vitórias no seu histórico, incluindo repetições.", RED)
    titles = {RANKS[k]["name"]: RANKS[k]["title"] for k in MINIS}
    rows = [
        f"**{name if category == 'boss' else titles[name]}**  ·  {count}×"
        for (category, name), count in wins.items()
        if category == "boss" or (category == "rank" and name in titles)
    ]
    first = (menu.index - 1) * 8
    field(
        card,
        f"Caças e mini-bosses  •  pág. {menu.index}",
        "\n".join(rows[first : first + 8]) or "Ainda não há vitórias registradas.",
    )
    menu.button("⬅️ Anterior", "prev", 0, disabled=menu.index <= 1)
    menu.button("➡️ Próxima", "next", 0, disabled=len(rows) <= first + 8)
    menu.button("↩️ Voltar", "boss", 0)
    return card


def hunt_info(menu, guild, data, table, hunt, bindings, busy):
    if hunt:
        card = hunt_card(hunt)
        menu.button("🔄 Atualizar caça", "caca", 0, style=PRIMARY)
    else:
        card = embed("👹 Caça narrada", "Nível 20  •  Mizunoe ou Oni Especial em diante", RED)
        places = " • ".join(f"<#{c}>" for c in sorted(destinations("boss", bindings, guild)))
        field(
            card,
            "📜 Invocação",
            f"Combine com o narrador <@&{RULES['narrator']}>. O líder paga 1 pergaminho por dois sorteios. "
            f"Uma elevação custa mais 1. Seu saldo é **{data['pergaminhos']}**.\n"
            f"`!boss invocar @líder [@aliados]`\n{places[:500]}  •  Regras em <#{RULES['boss_rules']}>",
        )
        for i, tier in enumerate(TIERS):
            names = [boss["name"] for boss in table if boss["tier"] == i]
            if names:
                field(card, tier, "  ·  ".join(names))
        if menu.test and not busy:
            cost = "1 pergaminho" if data["pergaminhos"] else "grátis"
            action = "invocar" if data["pergaminhos"] else "invocar-gratis"
            menu.button(f"🎲 Invocar solo • {cost}", action, 0, style=DANGER)
        elif busy:
            field(card, "Em atividade", busy)
    menu.button("📜 Loja", "loja", 0)
    menu.button("↩️ Voltar", "boss", 0)
    return card


def active_info(state, message, member, training, hunting):
    if state:
        quest = state.get("quest")
        if not quest:
            return "Luta livre  •  `!luta retomar`"
        stage = quest["stage"]
        title = RANKS.get(quest["key"], {}).get("title", quest["name"])
        url = f"https://discord.com/channels/{member.guild.id}/{quest['channel']}/{message}"
        return (
            f"**{title}**  •  Etapa {stage + 1}/{len(quest['stages'])}\n"
            f"{quest['stages'][stage]['name']}  •  {state['enemy_hp']}K de vida\n"
            f"[Abrir batalha]({url})"
        )
    if training:
        return training_info(training)
    if hunting:
        return f"Caça narrada em <#{hunting[1]}>  •  `!boss`"
    return ""


async def render(menu, db, member, channel):
    page = menu.page
    uid = member.id
    now = int(time.time())
    if page == "historia":
        return await story(menu, db, now)
    if page == "wiki":
        return wiki(menu)
    data = await db.progress(uid)
    wins = await db.victories(uid)
    if page == "registro":
        return records(menu, wins)
    if page == "mural":
        return board(menu, data, wins)
    contributions = []
    if menu.test and (page in ("mundial", "boss") or menu.filter == "mundial"):
        contributions, end = await world_progress(db, now)
        if page == "mundial":
            return world(menu, contributions, end)
    bindings = await db.mission_channels()
    message = await db.panel_message("luta", uid)
    training = await db.training(uid)
    hunting = await db.hunting(uid)
    busy = "Conclua a atividade em andamento." if message or training or hunting else ""
    if page in ("ativa", "inicio"):
        state = await db.panel("luta", uid) if message else None
        activity = active_info(state, message, member, training, hunting)
        if page == "ativa":
            card = embed("⚔️ Missão ativa", activity or "Nenhuma missão em andamento.", AMBER)
            if state:
                field(
                    card,
                    "Rever o turno",
                    "Use `!missao retomar` no canal original. Para encerrar sem prêmio, use `!missao abandonar`.",
                )
            elif training:
                menu.button("🥋 Treinos", "treinos", 0)
            elif hunting and hunting[1] == channel.id:
                menu.button("👹 Ver caça", "caca", 0)
            elif not hunting:
                menu.button("📋 Procurar missões", "catalogo", 0, style=PRIMARY)
            menu.button("🏠 Início", "inicio", 0)
            return card
    roles = role_ids(member)
    if page in ("caca", "boss"):
        table = TABLES["cacar-boss-humano" if config.ONI in roles else "cacar-boss-oni"]
        hunt = await db.hunt(channel.id)
        if page == "caca":
            return hunt_info(menu, db.id, data, table, hunt, bindings, busy)
    stats_ready = True
    if not menu.test:
        player = await db.player(uid)
        stats_ready = min(player["Vida"], player["Velocidade"]) > 0
    entries = catalog(member, channel, data, bindings, now, busy, stats_ready)
    if page == "boss":
        return bosses(menu, entries, wins, table, hunt, contributions)
    if page == "detalhe":
        return detail(menu, entries)
    picks = recommended(entries, member, data, wins)
    if page == "inicio":
        return home(menu, member, data, activity, picks)
    seals = {(category, name) for user, category, name in contributions if user == uid}
    if len(contributions) == SEALS and menu.filter == "mundial":
        return world(menu, contributions, end)
    return listing(menu, entries, picks, data, seals)
