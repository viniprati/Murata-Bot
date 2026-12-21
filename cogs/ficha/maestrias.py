from maestrias import MASTERIES, active_level
from utils import embed, role_ids


def mastery_list(member, levels):
    result = embed(
        f"Maestrias • {member.display_name}",
        "Use `!maestria água` para conhecer os aprimoramentos. A fração indica o progresso registrado.\n"
        "O treino exige nível 35, atributos máximos, vitória contra a lenda e 4 h por dia, um dia por aprimoramento.",
    )
    for group in ("Caçadores", "Onis"):
        lines = [
            f"`{key}` · {school['name']} · **{levels.get(key, 0)}/{len(school['upgrades'])}**"
            for key, school in MASTERIES.items()
            if school["group"] == group
        ]
        result.add_field(name=group, value="\n".join(lines), inline=False)
    return result


def mastery_card(member, key, level):
    school = MASTERIES[key]
    active = active_level(key, level, role_ids(member), member.guild.id)
    hunter = school["group"] == "Caçadores"
    rules = (
        "Caçadores precisam ser prodígios e ter ao menos o posto de Tsuguko. O Hashira segue o próprio posto e o Tsuguko segue o mestre. A troca de posto exige novo treino e duelo. Esgrimas especiais exigem os requisitos de <#1557543595592908810>."
        if hunter
        else "Onis precisam do rank <@&1014652407059320842> ou superior e do cargo <@&1014637833409024081>. Luas Superiores seguem a própria posição. Com quebra da maldição, qualquer escola fica disponível a partir de <@&1064919111307640872>."
    )
    lines = [
        f"**{i}** {'✓' if i <= active else '·'} {upgrade['text']}"
        for i, upgrade in enumerate(school["upgrades"], 1)
    ]
    if "exclusive" in school:
        lines[-1] += f" (exclusivo de <@&{school['exclusive']}>)"
    result = embed(
        f"{school['name']} • {level}/{len(lines)}", f"{school['requires']}\n\n" + "\n".join(lines)
    )
    result.add_field(
        name="Treino e registro",
        value=rules
        + "\nNível 35, atributos máximos e 4 h por dia, um dia por aprimoramento. A equipe valida os requisitos e registra o progresso. ✓ indica os efeitos disponíveis pelo registro e posto.",
        inline=False,
    )
    result.add_field(
        name="Duelo com a lenda",
        value=(
            "Hashiras enfrentam a lenda sozinhos e podem ajudar o Tsuguko com metade do dano."
            if hunter
            else "Luas Superiores enfrentam a lenda sozinhas, exceto a dupla do Superior 6. Ao ajudar o rank <@&1014652407059320842>, causam metade do dano."
        )
        + " O cargo <@&967191962669158442> permite reproduzir naquele combate uma técnica aprimorada usada pela lenda. Confira a redução de um dia com a equipe.",
        inline=False,
    )
    return result
