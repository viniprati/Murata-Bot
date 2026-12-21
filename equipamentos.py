from game import GameError, load_data, normalize

EQUIPMENT = load_data("equipamentos")
STYLES = {
    882274456968527913: "Espingarda",
    1115212849342591097: "Animal",
    1115212846628872232: "Soryuu",
    1169778650732822530: "Foices",
    1162054441365667950: "Leque de Ferro",
    1518739275997511770: "Kendo",
    1115073535447150672: "Shinobi",
}
SOUND_HASHIRA = 930999386006257714


def equipment_id(query):
    text = normalize(query)
    for key, item in EQUIPMENT.items():
        if text in (key, normalize(item["name"]), *item.get("aliases", ())):
            return key
    raise GameError("Item desconhecido. Consulte `!equipamentos`.")


def styles(roles):
    names = [name for role, name in STYLES.items() if role in roles]
    limit = 2 if SOUND_HASHIRA in roles else 1
    if len(names) > limit:
        names.append(f"⚠️ Revise os cargos com a equipe (máximo {limit}).")
    return " · ".join(names) or "Nenhum"
