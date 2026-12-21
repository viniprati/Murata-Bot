from typing import ClassVar

from cogs._catalogo import CatalogView
from equipamentos import EQUIPMENT
from game import normalize
from maestrias import MASTERIES
from utils import embed, role_ids


class MasteryCatalog(CatalogView):
    tabs: ClassVar = {"cacadores": "⚔️ Caçadores", "onis": "👹 Onis", "progresso": "📈 Progresso"}

    def __init__(self, ctx, member):
        super().__init__(ctx)
        self.member = member

    async def page(self, key, *, wait_timeout):
        async with self.db.session(self.guild.id, wait_timeout=wait_timeout) as db:
            levels = await db.masteries(self.member.id)
        result = embed(
            f"📚 Maestrias • {self.member.display_name}",
            f"Consulte os níveis registrados ou use `{self.prefix}maestria água` para ver os requisitos e efeitos.",
        )
        for group in ("Caçadores", "Onis"):
            if key not in (None, "progresso", normalize(group)):
                continue
            schools = [(code, s) for code, s in MASTERIES.items() if s["group"] == group]
            learned = [(code, s) for code, s in schools if code in levels]
            if key is None:
                result.add_field(
                    name=group, value=f"**{len(learned)}/{len(schools)}** escolas com progresso"
                )
                continue
            entries = learned if key == "progresso" else schools
            if entries:
                lines = [
                    f"`{code}` · {s['name']} · **{levels.get(code, 0)}/{len(s['upgrades'])}**"
                    for code, s in entries
                ]
                result.add_field(name=group, value="\n".join(lines), inline=False)
        if key == "progresso" and not levels:
            result.description = "Este personagem ainda não tem maestrias registradas."
        result.set_footer(
            text="Nível 35, atributos máximos e vitória sobre a lenda • Treino de 4 h por dia, um dia por aprimoramento"
        )
        return result


class EquipmentCatalog(CatalogView):
    tabs: ClassVar = {"todos": "⚔️ Todos", "meus": "🎒 Meus itens", "equipado": "⭐ Equipado"}

    async def page(self, key, *, wait_timeout):
        if key == "todos":
            entries = list(EQUIPMENT)
            hint = f"Confira o que você possui em **Meus itens**. Use `{self.prefix}equipar código` para destacar um item."
        else:
            async with self.db.session(self.guild.id, wait_timeout=wait_timeout) as db:
                if member := self.guild.get_member(self.owner):
                    await db.sync_equipment(self.owner, role_ids(member))
                owned = await db.equipment(self.owner)
            entries = [k for k, active in owned.items() if key == "meus" or active]
            hint = (
                f"Use `{self.prefix}desequipar` para guardar o item."
                if key == "equipado"
                else f"Use `{self.prefix}equipar código` para destacar um item no status."
            )
        lines = [f"`{code}` · {EQUIPMENT[code]['name']}" for code in entries]
        if not lines:
            hint = (
                "Você ainda não possui equipamentos."
                if key == "meus"
                else "Nenhum item equipado. Escolha um em **Meus itens**."
            )
        description = "\n".join(lines) + "\n\n" + hint if lines else hint
        return embed(f"Equipamentos • {self.tabs[key]}", description)
