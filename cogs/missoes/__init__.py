async def setup(bot):
    from .cog import Missoes

    await bot.add_cog(Missoes(bot))
