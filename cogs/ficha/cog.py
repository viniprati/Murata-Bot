import discord
from discord.ext import commands

import config
from equipamentos import EQUIPMENT, equipment_id
from game import GameError, character_class, image_url, normalize
from maestrias import MASTERIES, mastery_id
from utils import allowed, embed, profile_roles, registrar_only, report, require_embed, role_ids

from .cadastro import Registration
from .maestrias import mastery_card, mastery_list
from .views import ProfileView


class Ficha(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if after.bot or not allowed(after.guild.id) or before.roles == after.roles:
            return
        async with self.bot.db.session(after.guild.id) as db:
            if await db.character(after.id) is not None:
                await db.sync_roles(after.id, role_ids(after), previous=role_ids(before))
            else:
                await db.sync_equipment(after.id, role_ids(after), role_ids(before))
                await db.sync_skill_group(after.id, role_ids(after))

    @commands.command(aliases=["criar-ficha", "editarficha", "editar-ficha"], ignore_extra=False)
    async def criarficha(self, ctx):
        """Cria ou edita os dados públicos do seu personagem."""
        require_embed(ctx)
        async with self.bot.db.session(ctx.guild.id) as db:
            profile = await db.profile(ctx.author.id)
        editing = ctx.invoked_with.lower().startswith("editar")
        if profile and not editing:
            raise GameError("Você já tem uma ficha. Use `!editarficha` para atualizá-la.")
        if editing and not profile:
            raise GameError("Use `!criarficha` para cadastrar seu personagem.")
        await ctx.send(
            embed=embed(
                "Editar ficha" if editing else "Criar ficha",
                "Preencha os dados do personagem. Só o nome é obrigatório. Você verá uma prévia privada antes de publicar em `!status`. A imagem da classe tem prioridade sobre a imagem padrão.",
            ),
            view=Registration(ctx, profile),
        )

    @commands.command(ignore_extra=False)
    async def maestrias(self, ctx, membro: discord.Member = None):
        """Mostra o catálogo e o progresso registrado."""
        member = membro or ctx.author
        async with self.bot.db.session(ctx.guild.id) as db:
            levels = await db.masteries(member.id)
        await ctx.send(embed=mastery_list(member, levels))

    @commands.command()
    async def maestria(self, ctx, *, escola: str = ""):
        """Consulta os requisitos e os efeitos de uma maestria."""
        async with self.bot.db.session(ctx.guild.id) as db:
            levels = await db.masteries(ctx.author.id)
        if escola:
            key = mastery_id(escola)
            result = mastery_card(ctx.author, key, levels.get(key, 0))
        else:
            result = mastery_list(ctx.author, levels)
        await ctx.send(embed=result)

    @commands.command()
    @registrar_only()
    async def setmaestria(self, ctx, membro: discord.Member, *, progresso: str):
        """Registra o nível após conferir o treino e a vitória sobre a lenda."""
        name, _, value = normalize(progresso).rpartition(" ")
        if not name or (
            value != "remove" and not (value.isdecimal() and len(value) <= 2 and int(value) > 0)
        ):
            raise GameError(
                "Use `!setmaestria @membro água 2` ou `!setmaestria @membro água remove`."
            )
        key = mastery_id(name)
        level = 0 if value == "remove" else int(value)
        async with self.bot.db.admin(ctx.guild.id, ctx.author.id, "setmaestria") as db:
            await db.set_mastery(membro.id, key, level)
        await report(
            ctx,
            "Maestria atualizada",
            f"{membro.mention} · {MASTERIES[key]['name']} · nível {level}",
        )

    @commands.command()
    async def equipamentos(self, ctx):
        """Lista equipamentos disponíveis e seus códigos."""
        lines = [f"`{key}` · {item['name']}" for key, item in EQUIPMENT.items()]
        await ctx.send(
            embed=embed(
                "⚔️ Equipamentos",
                "\n".join(lines)
                + "\n\nConfira `!itens` e use `!equipar código` para destacar um item.",
            )
        )

    @commands.command(aliases=["removeitem"])
    @registrar_only()
    async def setitem(self, ctx, membro: discord.Member, *, item: str):
        """Registra ou remove um equipamento."""
        remove = ctx.invoked_with.lower() == "removeitem" or normalize(item).endswith(" remove")
        if normalize(item).endswith(" remove"):
            item = item.rsplit(maxsplit=1)[0]
        key = equipment_id(item)
        async with self.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            await db.change_equipment(membro.id, key, role_ids(membro), remove)
        await report(
            ctx,
            "Item removido" if remove else "Item registrado",
            f"{membro.mention} · {EQUIPMENT[key]['name']}",
        )

    @commands.command()
    async def equipar(self, ctx, *, item: str):
        """Destaca um item do inventário no status."""
        key = equipment_id(item)
        async with self.bot.db.session(ctx.guild.id) as db:
            await db.equip(ctx.author.id, key, role_ids(ctx.author))
        await ctx.send(embed=embed("Item equipado", EQUIPMENT[key]["name"]))

    @commands.command(ignore_extra=False)
    async def desequipar(self, ctx):
        """Retira o destaque sem remover o item do inventário."""
        async with self.bot.db.session(ctx.guild.id) as db:
            await db.equip(ctx.author.id, None, role_ids(ctx.author))
        await ctx.send("Equipamento guardado no inventário.")

    @commands.command()
    async def familias(self, ctx):
        """Lista os nomes disponíveis para !setfamilia."""
        async with self.bot.db.session(ctx.guild.id) as db:
            names = await db.families()
        await ctx.send(embed=embed("Famílias disponíveis", " · ".join(names)))

    @commands.command(
        aliases=["st", "inventario", "inventário", "inv", "itens", "habilidades", "invhab"]
    )
    async def status(self, ctx, membro: discord.Member = None):
        """Abre a ficha, os itens e as habilidades de um membro."""
        name = normalize(ctx.invoked_with)
        section = (
            "status"
            if name in ("status", "st")
            else "habilidades"
            if name in ("habilidades", "invhab")
            else "itens"
        )
        view = ProfileView(ctx, membro or ctx.author)
        await ctx.send(embed=await view.page(section), view=view)

    @commands.command(aliases=["imagem", "imagem-status", "setimagem", "aparencia", "aparência"])
    async def imagemstatus(self, ctx, url: str = ""):
        """Atualiza a imagem da classe atual com um link direto ou anexo."""
        require_embed(ctx)
        if ctx.message.attachments:
            attachment = ctx.message.attachments[0]
            if not (attachment.content_type or "").startswith("image/"):
                raise GameError("O anexo precisa ser uma imagem ou GIF.")
            url = attachment.url
        link = image_url(url)
        kind = character_class(profile_roles(ctx.author))
        if kind is None:
            raise GameError("É preciso ter um cargo de classe para atualizar a imagem.")
        picture = config.CLASSES[kind][1]
        async with ctx.bot.db.session(ctx.guild.id) as db:
            player = await db.player(ctx.author.id)
            player[picture] = link
            await db.save(ctx.author.id, player)
        await ctx.send(
            embed=embed("Imagem da ficha atualizada", ctx.author.mention).set_image(url=link)
        )

    @commands.command(aliases=["top", "rank", "ranking", "lb"])
    async def leaderboard(self, ctx):
        """Mostra os dez membros com mais pontos."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            ranking = await db.ranking()
        lines = [f"**{i}º** <@{uid}> · {score} pontos" for i, (uid, score) in enumerate(ranking, 1)]
        await ctx.send(
            embed=embed(
                "🏆 Ranking • Top 10", "\n".join(lines) or "Ainda não há pontuação.", 0xECC440
            )
        )


async def setup(bot):
    await bot.add_cog(Ficha(bot))
