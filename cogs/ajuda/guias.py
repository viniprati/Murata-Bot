"""Capítulos da ajuda. Os exemplos usam ! e acompanham o prefixo de quem abriu o guia."""

from dataclasses import dataclass, replace

import config
from cogs.missoes.bosses import narrates
from utils import has_guild_permission, is_registrar


@dataclass(frozen=True)
class Guide:
    icon: str
    title: str
    hint: str
    color: int
    fields: tuple[tuple[str, str], ...]


MOON = 0x8294FF
JADE = 0x39BC9E
GOLD = 0xE8AA53
RED = 0xE47371
VIOLET = 0xAE88EF

PUBLIC = {
    "inicio": Guide(
        "🌙",
        "Murata • Primeiros passos",
        "Da criação da ficha à primeira luta",
        MOON,
        (
            (
                "01  ·  Crie seu personagem",
                "Use `!criarficha`, preencha o nome e confira a prévia antes de publicar.",
            ),
            (
                "02  ·  Descubra sua origem",
                "Veja as opções com `!rolls-iniciais`. Abra **Rolls** no menu para escolher o que sortear.",
            ),
            (
                "03  ·  Prepare sua primeira luta",
                "Confira Vida e Velocidade em `!status`. Com os atributos prontos, pratique com `!luta oni1`.",
            ),
        ),
    ),
    "ficha": Guide(
        "📋",
        "Ficha e status",
        "Edite o personagem e consulte seus atributos",
        MOON,
        (
            (
                "Criar ou editar",
                "`!criarficha` abre o cadastro. Só o nome é obrigatório.\n`!editarficha` permite revisar o perfil antes de salvar.",
            ),
            (
                "Aparência",
                "Envie `!imagemstatus` com uma imagem anexada ou um link direto. A imagem da classe tem prioridade sobre a do perfil.",
            ),
            (
                "Consultar uma ficha",
                "`!status` abre sua ficha. Use **Habilidades** e **Itens** para trocar de aba na mesma mensagem.\n`!status @membro` mostra outro jogador.",
            ),
            (
                "Entender seus números",
                "Vida indica quanto dano você suporta. Velocidade entra no ataque básico. Humanos e híbridos usam Fôlego. Onis usam Energia.\n`!top` mostra os dez maiores placares.",
            ),
        ),
    ),
    "rolls": Guide(
        "🎲",
        "Rolls",
        "Escolha sua família, seus sentidos e sua escola",
        GOLD,
        (
            (
                "Antes de sortear",
                "`!rolls-iniciais` explica as chances iniciais. Veja o saldo atual em `!inv`. Cada sorteio consome um roll da categoria.",
            ),
            (
                "Para qualquer raça",
                "`!prodigio` sorteia seu talento. `!sentido` sorteia seu sentido especial. Consulte as famílias disponíveis em `!familias`.",
            ),
            (
                "Caminho humano",
                "`!familia-humano` sorteia a família e `!resp` a respiração.\n`!marca` e `!marechi` têm saldos próprios.",
            ),
            ("Caminho oni", "`!familia-oni` sorteia a família. `!demon` sorteia a Kekkijutsu."),
            (
                "Perdeu a mensagem?",
                "`!ultimo-roll` recupera o último resultado sem gastar outra tentativa.",
            ),
        ),
    ),
    "inventario": Guide(
        "🎒",
        "Inventário e trocas",
        "Consulte saldos, use itens e faça doações",
        GOLD,
        (
            (
                "Conferir o que você tem",
                "`!inv` ou `!itens` exibe rolls, consumíveis, equipamentos e espólios de bosses.",
            ),
            (
                "Usar um consumível",
                "`!usar statusextra 10` aplica até 10K nos atributos, respeitando seu rank.\n`!usar ts` consome um Timeskip. Use `hs` para HalfSkip.",
            ),
            (
                "Abrir um espaço extra",
                "`!usar slotfam` libera um slot de família.\n`!usar slotrk` libera um slot de respiração ou Kekkijutsu.",
            ),
            (
                "Doar para outra pessoa",
                "`!doar resp @membro 1` transfere um roll de respiração. Troque **@membro** pela menção do destinatário. Use `all` apenas se quiser transferir todo o saldo desse item.",
            ),
        ),
    ),
    "equipamentos": Guide(
        "🗡️",
        "Equipamentos",
        "Escolha qual item destacar na ficha",
        GOLD,
        (
            (
                "Explorar o catálogo",
                "`!equipamentos` mostra as peças do servidor.\n`!equipamentos meus` filtra as que você possui.",
            ),
            (
                "Destacar uma peça",
                "Se tiver a Espada de Obanai, use `!equipar obanai`. Confira o destaque em `!status` ou `!equipamentos equipado`.",
            ),
            (
                "Guardar o item",
                "`!desequipar` retira o destaque e mantém a peça no inventário. O destaque é visual.",
            ),
        ),
    ),
    "habilidades": Guide(
        "🔮",
        "Habilidades",
        "Veja as vagas por raça e seus slots",
        VIOLET,
        (
            (
                "Encontrar uma habilidade",
                "Abra `!hablist` e escolha **Humano**, **Oni** ou **Neutra**. Você também pode ir direto com `!hablist oni`.",
            ),
            (
                "Ler as vagas",
                "O primeiro número mostra quantas pessoas já têm a habilidade. O segundo é o limite. Quando houver cotas, confira também a sua raça.",
            ),
            (
                "Consultar seus slots",
                "`!habilidades` mostra as habilidades da sua ficha. Você tem três slots comuns. As extras aparecem à parte. Para registrar uma conquista, informe o ID à equipe.",
            ),
        ),
    ),
    "tecnicas": Guide(
        "🌊",
        "Técnicas e guias",
        "Encontre as formas de respiração e as artes dos onis",
        MOON,
        (
            (
                "Escolher um estilo",
                "Abra `!guia` e procure sua escola. Experimente `!guia agua` ou `!guia akaza` para ver os comandos.",
            ),
            (
                "Consultar um golpe",
                "`!tecnicas` lista as categorias. `!tecnicas agua` filtra o catálogo.\n`!agua1` e `!soco` exibem a descrição no chat. Alguns golpes exigem cargos.",
            ),
            (
                "Usar em batalha",
                "No painel de luta, abra **Habilidades** para conferir os golpes disponíveis. Escolha **Técnica** e digite o nome, como `agua1`.",
            ),
            (
                "Marca do caçador",
                "`!marca agua` consulta a técnica. Usar `!marca` sozinho gasta um roll.",
            ),
        ),
    ),
    "maestrias": Guide(
        "✨",
        "Maestrias",
        "Confira os requisitos e os aprimoramentos da escola",
        VIOLET,
        (
            (
                "Escolher a escola",
                "Em `!maestrias`, veja as escolas de caçadores e onis. Consulte **Progresso** para conferir os níveis já registrados.",
            ),
            (
                "Preparar o desafio",
                "`!maestria água` explica requisitos, lenda e benefícios. Use `!lenda agua` para consultar o adversário.",
            ),
            (
                "Depois do treino",
                "Peça à equipe que valide a vitória e o treinamento. Confira o resultado em `!maestrias`. Para consultar outro personagem, use `!maestrias @membro`.",
            ),
        ),
    ),
    "combate": Guide(
        "⚔️",
        "Combate",
        "Pratique um turno e aprenda a finalizar",
        RED,
        (
            (
                "01  ·  Abra uma luta livre",
                "`!luta oni1` usa uma cópia da ficha para praticar. Se Vida ou Velocidade estiver zerada, fale com um registrador. Para ganhar recompensas, comece por `!missoes`.",
            ),
            (
                "02  ·  Escolha sua ação",
                "**Atacar** usa seu golpe básico. **Defender** reduz o dano e **Desviar** pode evitá-lo. Em **Técnica**, digite o comando de um golpe disponível.",
            ),
            (
                "03  ·  Recupere o recurso",
                "Use **Respirar** para recuperar Fôlego ou **Descansar** para recuperar Energia. Cada recuperação consome um turno.",
            ),
            (
                "04  ·  Finalize a batalha",
                "Quando o inimigo cair, use **Decapitar** ou **Devorar**. Se perder o painel, use `!luta retomar`.\n⚠️ `!luta reset` encerra a batalha e conta como fuga na semanal.",
            ),
        ),
    ),
    "missoes": Guide(
        "📜",
        "Missões",
        "Escolha uma rota, confira prêmios e retome a luta",
        RED,
        (
            (
                "Missões de rank",
                "Abra `!missoes` ou `.missao`. Em **Procurar missões**, filtre e escolha uma rota para ver detalhes antes de aceitar. **Recomendadas** mostra as disponíveis aqui. Após vencer, humanos aguardam 20 min e onis, 40 min.",
            ),
            (
                "Mural e chefes",
                "`!missao mural` mostra suas metas. Em teste, complete contratos com escolhas e quebre selos do chefe mundial. Veja as caças e o registro em `!missao bosses`.",
            ),
            (
                "Marcos e pergaminhos",
                "A cada 25 conclusões, ganhe 50K nos atributos e 2 rolls all, com 1 de prodígio. Um resultado de 96 ou mais no d100 rende um Pergaminho Místico.",
            ),
            (
                "Semanal • nível 15",
                "`!missao semanal` abre o desafio. Use uma única escola e derrote os dois NPCs para receber os tokens e mais 2 de bônus. Fugir ou abandonar bloqueia a semanal por 3 dias.",
            ),
            (
                "Voltar ou consultar resultados",
                "`!missao retomar` reabre o combate. `!missoes historico` mostra os recibos. Consulte `!missoes eventos` para encontrar os anúncios.",
            ),
        ),
    ),
    "treinos": Guide(
        "🥋",
        "Treinos",
        "Treine sozinho ou convide outros jogadores",
        JADE,
        (
            (
                "Básico • 1 a 5 horas",
                "`!treino basico 2` inicia duas horas. Ao concluir, ganhe 10K nos atributos. O intervalo entre treinos é de 12 horas.",
            ),
            (
                "Pesado • 10 minutos",
                "Depois de usar `!treino pesado`, evite enviar mensagens ou interagir com outros painéis. O ganho é de 10K, ou 20K para prodígios. A espera é de 16 horas.",
            ),
            (
                "Em grupo",
                "`!treino grupo 1` abre um convite de uma hora. Após os participantes entrarem, o líder clica em **Começar**. Cada hora rende 20K e um roll por pessoa.",
            ),
            (
                "Receber a recompensa",
                "Volte ao canal de origem e use `!treino concluir`. Em grupo, uma pessoa conclui para todos. `!treino cancelar` encerra sem prêmio.",
            ),
        ),
    ),
    "bosses": Guide(
        "👹",
        "Caça aos bosses",
        "Prepare a equipe e obtenha um pergaminho",
        RED,
        (
            (
                "Requisitos",
                "Alcance o nível 20 e pelo menos o posto de Mizunoe ou Oni Especial. Consulte `!missoes boss` para ver os canais e as regras de equipe.",
            ),
            (
                "Como conseguir um pergaminho",
                "Vença missões de rank para ter chance de receber um. Outra opção é abrir `!missoes loja`. O comando `!pergaminho` compra uma unidade por 5 tokens.",
            ),
            (
                "Enfrentar o boss",
                "Combine com o narrador quem vai pagar a invocação. Ele sorteia dois bosses. O líder pode gastar outro pergaminho para elevar uma raridade. Acompanhe a caça com `!boss`.",
            ),
            (
                "Depois da vitória",
                "O narrador confirma o resultado. Veja o recibo em `!missoes historico` e os espólios em `!itens`. A equipe valida escolhas e cargos especiais.",
            ),
        ),
    ),
}


def guides(member):
    pages = PUBLIC.copy()
    if config.has_test_channel(member.guild.id):
        missions = pages["missoes"]
        pages["missoes"] = replace(
            missions,
            fields=(
                (
                    "Missões de rank",
                    "Escolha uma rota em `.missao` ou comece com `.missao kanoe`. Envie os golpes pelo chat. `!golpes` mostra as opções. No teste você pode repetir sem espera.",
                ),
                *missions.fields[1:3],
                (
                    "Semanal",
                    "Abra `!missao semanal` e escolha seu lado. Use uma única escola e derrote os dois NPCs para receber os tokens e mais 2 de bônus.",
                ),
                missions.fields[-1],
            ),
        )
        pages["combate"] = replace(
            pages["combate"],
            fields=(
                (
                    "01  ·  Inicie uma missão",
                    "Use `.missao ficha` para preparar o personagem e `.missao kanoe` para começar. Envie uma ação por mensagem e aguarde a resposta.",
                ),
                (
                    "02  ·  Leia o adversário",
                    "Use `!atacar`, `!desviar` ou `!defender`. O bot mostra o dano e a vida dos dois. Cada participante joga a própria luta.",
                ),
                (
                    "03  ·  Use uma técnica",
                    "Digite `!agua6` direto no chat. Consulte `!golpes`, `!golpes agua` ou `!golpes todos` sem gastar turno. Use `!respirar` para Fôlego ou `!descansar` para Energia.",
                ),
                (
                    "04  ·  Encerre ou retome",
                    "Quando o inimigo cair, use `!decapitar` ou `!devorar`. `!missao retomar` mostra a rodada. `!fugir` encerra sem prêmio.",
                ),
            ),
        )
        techniques = pages["tecnicas"]
        pages["tecnicas"] = replace(
            techniques,
            fields=(
                techniques.fields[0],
                (
                    "Consultar um golpe",
                    "Use `!tecnicas agua` para consultar o catálogo. Fora da luta, `!agua1` exibe a descrição de RP.",
                ),
                (
                    "Usar em batalha",
                    "Na luta, `!agua1` aplica o golpe e gasta um turno. `!golpes agua` lista as formas disponíveis e seus custos.",
                ),
                *techniques.fields[3:],
            ),
        )
        ficha = pages["ficha"]
        pages["ficha"] = replace(
            ficha,
            fields=(
                *ficha.fields,
                (
                    "Apoiador",
                    "`!apoiador` abre o resgate de teste e a fidelidade. Os botões respondem em privado.",
                ),
            ),
        )
    if is_registrar(member):
        pages["equipe"] = Guide(
            "📝",
            "Registradores",
            "Cadastre atributos, itens e habilidades",
            JADE,
            (
                (
                    "Atributos e nível",
                    "`!setar @membro vida 250` define 250K. `!setar @membro all +10` soma 10K aos atributos da raça.\n`!nivelmissao @membro 20` registra o nível local.",
                ),
                (
                    "Rolls, consumíveis e equipamentos",
                    "`!addroll @membro resp +1` • `!setinv @membro ts 2`\n`!setitem @membro obanai` • `!removeitem @membro obanai`",
                ),
                (
                    "Habilidades e maestria",
                    "`!sethab @membro 6` adiciona uma habilidade. `!resethab @membro comuns` pede confirmação antes de remover as comuns.\n`!setmaestria @membro água 2` registra o nível da escola.",
                ),
                (
                    "Famílias e VIPs",
                    "Consulte `!familias` antes de usar `!setfamilia @membro Tomioka`. `!setvip @membro rui` concede o VIP e os benefícios.",
                ),
            ),
        )
        pages["registros"] = Guide(
            "🔎",
            "Registros",
            "Consulte alterações, transações e missões",
            JADE,
            (
                (
                    "Auditar a ficha",
                    "`!historico @membro vida` lista os ajustes de Vida.\n`!logs @registrador` mostra as ações de quem registrou.",
                ),
                (
                    "Conferir prêmios e transferências",
                    "`!logmissoes @membro` mostra os recibos.\n`!transacoes @membro` mostra entradas e saídas de itens.",
                ),
                (
                    "Conferir habilidades",
                    "`!habusuarios` lista os titulares. `!registrarhab @membro` confere o cadastro automático de uma pessoa.",
                ),
                ("Acompanhar um duelo", "`!pvp` abre o painel manual de combate no canal."),
            ),
        )
    if narrates(member):
        pages["narracao"] = Guide(
            "🎙️",
            "Narração",
            "Conduza uma caça do sorteio ao resultado",
            RED,
            (
                (
                    "01  ·  Confirmar o líder",
                    "`!boss invocar @líder @aliado` sorteia dois bosses e debita um pergaminho do primeiro participante. Combine o gasto antes.",
                ),
                (
                    "02  ·  Escolher o adversário",
                    "`!boss elevar 1` gasta outro pergaminho para elevar a primeira opção. `!boss escolher 2` fixa a segunda opção para a luta.",
                ),
                (
                    "03  ·  Registrar o resultado",
                    "`!boss vencer` entrega os prêmios. `!boss derrota` e `!boss cancelar` encerram sem prêmio ou reembolso.",
                ),
            ),
        )
    management = []
    if config.has_test_channel(member.guild.id):
        management.append(
            (
                "Canais",
                "`!canalmissao mizunoe` simula a configuração só no banco de teste. O bot continua neste canal.",
            )
        )
    elif member.guild.id not in config.EXCLUSIVE_CHANNELS and has_guild_permission(
        member, "manage_guild"
    ):
        management.append(
            (
                "Canais",
                "Use `!canalmissao mizunoe` no destino. Para restaurar o canal original, use `!canalmissao mizunoe padrao`.",
            )
        )
    if has_guild_permission(member, "manage_messages"):
        management.append(
            ("Vagas", "`!sethabmax 6 15` ajusta o limite da habilidade 6 para 15 pessoas.")
        )
    if has_guild_permission(member, "mention_everyone"):
        management.append(
            (
                "Recomeçar",
                "⚠️ `!resetar @membro` reinicia a ficha e o progresso das missões. Confira a menção antes de enviar.",
            )
        )
    if config.in_test_mode(member.guild.id) or member.guild.owner_id == member.id:
        management.append(
            (
                "Dono do servidor",
                "Use `!habsetup` para restaurar limites. `!resetartudo` exige confirmação e afeta todas as fichas de teste deste canal."
                if config.has_test_channel(member.guild.id)
                else "Use `!habsetup` para consultar a restauração dos limites. `!resetartudo` exige confirmação e afeta todo o servidor.",
            )
        )
    if management:
        pages["gestao"] = Guide(
            "🛠️",
            "Gestão do servidor",
            "Configurações e reinícios da equipe",
            GOLD,
            tuple(management),
        )
    return pages
