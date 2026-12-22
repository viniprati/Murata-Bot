from discord.ext import commands

from utils import embed, has_guild_permission, is_registrar


class Ajuda(commands.Cog):
    @commands.command(aliases=["help", "murata"])
    async def ajuda(self, ctx):
        """Mostra os principais comandos da Night Vision."""
        result = embed(
            "🌙 Murata • Night Vision",
            "Os comandos aceitam `!` e `-`. Mencione o jogador para consultar a ficha dele.",
        )
        result.add_field(
            name="Ficha e inventário",
            inline=False,
            value="`!criarficha` • `!editarficha` • `-status [@membro]` • `!inv` • `!habilidades` • `!top`\n`!imagemstatus link` • `!doar resp @membro 1` • `!usar ts`",
        )
        result.add_field(
            name="Catálogos interativos",
            inline=False,
            value="`!hablist` • `!hablist humano` • `!hablist oni` • `!hablist neutra`\n`!itens` • `!equipamentos` • `!equipar obanai` • `!desequipar`\n`!maestrias [@membro]` • `!maestria água`",
        )
        result.add_field(
            name="Rolls",
            inline=False,
            value="`!rolls-iniciais` • `!prodigio` • `!sentido` • `!resp` • `!demon`\n`!familia-humano` • `!familia-oni` • `!marca` • `!marechi` • `!ultimo-roll`",
        )
        result.add_field(
            name="RPG e batalhas",
            inline=False,
            value="`!tecnicas` • `-guia agua` • `-agua1` • `-soco` • `-lenda agua`\n`!luta oni1` • `!luta reset` • `-marca-agua`",
        )
        result.add_field(
            name="📜 Missões e treinos",
            value="`!missoes` • `!missao rank` • `!missao semanal` • `!missao retomar`\n`!treino` • `!treino grupo 1` • `!pergaminho` • `!boss` • `!missoes historico`",
            inline=False,
        )
        if is_registrar(ctx.author):
            result.add_field(
                name="Equipe de missões",
                value="`!logmissoes @membro` • `!nivelmissao @membro 20` • `!canalmissao mizunoe` (gerenciar servidor) • `!boss invocar @líder` (narrador)",
                inline=False,
            )
            result.add_field(
                name="Registros",
                inline=False,
                value="`!historico @membro vida` • `!transacoes @membro` • `!logs @registrador`\n`!familias` • `!setfamilia @membro Tomioka`",
            )
            result.add_field(
                name="Gestão de fichas",
                inline=False,
                value="`!setitem @membro obanai` • `!removeitem @membro obanai`\n`!resethab @membro comuns` • `!setmaestria @membro água 2`",
            )
            result.add_field(
                name="Registradores",
                inline=False,
                value="`-setar @membro vida + 10` • `!setinv @membro ts 2`\n`!addroll @membro resp +1` • `!setvip @membro rui`\n`!sethab @membro 6` • `!habusuarios` • `!pvp`",
            )
        if has_guild_permission(ctx.author, "manage_messages"):
            result.add_field(name="Vagas", value="`!sethabmax 6 15`")
        if has_guild_permission(ctx.author, "mention_everyone"):
            result.add_field(name="Recomeçar", value="`!resetar @membro`")
        await ctx.send(embed=result)


async def setup(bot):
    await bot.add_cog(Ajuda())
