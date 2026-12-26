# Murata • Night Vision

Bot de RPG para Discord em Python 3.11 ou superior, com comandos de texto, botões e formulários em português. A organização segue o [HatsuTech](https://github.com/viniprati/HatsuTech), com uma pasta por módulo em `cogs/`. O Murata usa `discord.py`, `aiosqlite` e SQLite 3.37 ou superior.

## Início rápido

No Linux ou macOS, abra o terminal na pasta do projeto e execute uma vez.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

No Windows com PowerShell, use os comandos abaixo.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

1. Abra a aplicação no [Discord Developer Portal](https://discord.com/developers/applications). Na aba **Bot**, habilite **Message Content Intent** e **Server Members Intent**. O Murata usa esses [intents](https://discordpy.readthedocs.io/en/stable/intents.html#privileged-intents) para ler comandos com prefixo, identificar membros e consultar cargos.
2. No arquivo local `.env`, defina `DISCORD_TOKEN` com o token do bot. Mantenha o arquivo privado. Para restringir o bot ao seu servidor, preencha `ALLOWED_GUILD_IDS` com o ID dele. O campo aceita vários IDs separados por vírgulas. Vazio permite todos os servidores em que o bot entrar. Mensagens privadas são ignoradas.
3. Instale o bot no servidor com permissão para ver os canais, enviar mensagens e incorporar links. Para conceder VIP e slots, dê a permissão **Gerenciar cargos** e posicione o cargo do Murata acima dos cargos que ele atribui.
4. Confira `LOG_CHANNEL_ID` no `.env`. O padrão é o canal de registros da Night Vision. Use `0` para desativá-lo. Confira também os [IDs de cargos](docs/migracao.md#cargos-e-conteúdo) ao usar outro servidor.

Para iniciar com o ambiente virtual ativo, execute `python main.py`. O banco é criado automaticamente em `local/murata.sqlite3`. Em hospedagens, mantenha esse caminho em um volume persistente ou defina `DATABASE_PATH`. Guarde uma cópia do banco com o bot desligado antes de alterar os dados.

**Atualização de uma versão Python anterior** — pare o processo antigo e mantenha o mesmo `DATABASE_PATH`. Na primeira abertura, o Murata faz um backup e converte as quatro tabelas antigas para o [modelo relacional](docs/banco.md). Para trazer os dados do BDFD, use o [importador de fichas](docs/migracao.md).

**Primeiro teste no Discord** — envie `!ajuda`, abra `-status` e clique em **Itens**. Depois consulte `!guia agua`. Os prefixos `!` e `-` funcionam nos mesmos comandos e não requerem sincronização de comandos de barra.

### Canal exclusivo da Night Vision

No servidor `873215664553361478`, o Murata só responde no canal `1586032043698163883`. Ele ignora comandos e interações nos demais canais, inclusive em tópicos. Atividade fora desse canal não interrompe o treino pesado. Os registros administrativos ficam no banco e a resposta sai apenas no canal exclusivo.

**Modo de teste compartilhado.** Qualquer membro que puder enviar mensagens nesse canal pode usar todos os comandos, inclusive os da equipe, de narrador e de dono. Os jogadores podem editar ou reiniciar fichas uns dos outros no teste. `!resetartudo` exige confirmação e afeta todo o grupo de teste. VIPs e slots são simulados. Nenhum comando de teste adiciona ou remove cargos do Discord.

Use `!ajuda` para consultar os comandos. Técnicas e missões estão abertas sem cargo ou nível. Use `!luta` mesmo sem ficha e `!treino simular` para concluir um treino imediatamente. As missões podem ser repetidas sem espera. Sorteios, uso de consumíveis e compra de pergaminhos não exigem saldo. As doações usam o inventário de teste. As regras de combate e os limites da ficha continuam valendo.

Para testar o [combate solo pelo chat](docs/missoes.md#combate-pelo-chat-na-night-vision), envie `.missao ficha` e depois `.missao kanoe`. Aguarde a resposta a cada ação. Use `!desviar`, `!defender` ou uma técnica como `!agua6`. Consulte `!golpes` sem gastar turno e use `!missao retomar` para rever a luta.

O canal usa um SQLite separado ao lado de `DATABASE_PATH`, com o sufixo `.teste-1586032043698163883.sqlite3`. As fichas de teste começam do zero e persistem entre reinícios. `!canalmissao` altera apenas os dados de teste e mantém o bot neste canal. Para encerrar o teste e voltar às fichas e permissões oficiais, remova a entrada da Night Vision em `EXCLUSIVE_CHANNELS` no [config.py](config.py) e atualize o bot. O servidor de testes separado continua com as regras próprias.

### Demonstração de Apoiador

Use `!apoiador` no canal exclusivo. **Minha fidelidade** consulta o vínculo da tag e o cargo sem gastar o resgate. **Resgatar** simula aprovação para qualquer participante, credita o pacote na ficha de teste e mostra o d1000 em privado. A bio continua sob conferência da equipe. O painel não entrega nem remove cargos.

Cada ficha tem um único recibo, mesmo com vários painéis. Clique novamente para consultar ou terminar de escolher o bônus. Timeskip entra no inventário. Reroll de habilidade e Up All ficam como vales em `!itens`. O primeiro resgate inicia o tempo simulado. Reiniciar uma ficha libera outro resgate e preserva esse tempo. Nesta demonstração, os cinco rolls iniciais recebem apenas o adicional da faixa atual, totalizando 5, 8, 10 ou 13 por tipo básico.

## Hospedagem na Discloud

O [discloud.config](discloud.config) usa `main.py`, tipo `bot`, [Python 3.13](https://docs.discloud.com/configurations/discloud.config/versions) e 2 GB de RAM (`RAM=2000`).

1. Instale as dependências e preencha o [arquivo .env](https://docs.discloud.com/faq/general-questions/.env-file) conforme o início rápido. Se quiser limitar o Murata à Night Vision, preencha `ALLOWED_GUILD_IDS`. Mantenha `DATABASE_PATH=local/murata.sqlite3`.
2. Para o **primeiro envio**, execute `python -m scripts.empacotar_discloud --com-env` na raiz. Isso gera `dist/Murata-Discloud-privado.zip` com o token. Envie esse arquivo somente ao [painel da Discloud](https://discloud.com/dashboard/app/create), em **Upload ZIP**. Apague a cópia privada do ZIP após o envio e mantenha o seu `.env` local protegido.
3. Pare qualquer outra instância do mesmo bot antes de iniciar a hospedada. Confira as mensagens `SQLite pronto` e `Murata conectado como` nos logs. Teste `!ajuda` e `!status` no Discord. Se o login falhar, confira o token e os dois intents indicados no início rápido.
4. Para **atualizar** o código, execute `python -m scripts.empacotar_discloud` sem opções. Envie `dist/Murata-Discloud.zip` como [commit da aplicação existente](https://docs.discloud.com/faq/general-questions/how-to-commit). Esse ZIP omite o `.env` e a pasta `local/`, preservando os arquivos remotos nesses caminhos. O [arquivo .discloudignore](.discloudignore) também exclui esses dados em clientes que o utilizam.

Os dois pacotes levam `main.py`, `requirements.txt` e `discloud.config` na raiz, além dos módulos, catálogos e migrações. O primeiro envio cria um banco vazio se ainda não houver um. Para levar fichas existentes, transfira uma cópia consistente do banco separadamente, com o bot parado. Faça backup antes de remover, recriar ou atualizar a aplicação.

## Comandos

| Objetivo | Exemplos |
| --- | --- |
| Cadastrar ou editar seu personagem | `!criarficha`, `!editarficha` |
| Ver e destacar equipamentos | `!equipamentos`, `!itens`, `!equipar obanai`, `!desequipar` |
| Consultar maestrias | `!maestrias [@membro]`, `!maestria água`, `!maestria lua-superior`, `!maestria lua-hashira` |
| Consultar jogador | `-status`, `-status @membro`, `!inv`, `!habilidades`, `!top` |
| Trocar imagem da classe | `!imagemstatus https://exemplo.com/imagem.gif` ou anexe uma imagem à mensagem |
| Consultar rolls | `!rolls-iniciais`, `!ultimo-roll` |
| Sortear | `!prodigio`, `!sentido`, `!familia-humano`, `!familia-oni`, `!resp`, `!demon`, `!marca`, `!marechi` |
| Doar ou usar | `!doar resp @membro 1`, `!doar ts @membro all`, `!usar statusextra 10`, `!usar slotfam` |
| Consultar habilidades | `!hablist`, `!hablist humano`, `!hablist oni`, `!hablist neutra` |
| Consultar famílias disponíveis | `!familias` |
| Explorar o RPG | `!tecnicas`, `!tecnicas agua`, `-guia agua`, `-guia akaza`, `-lenda vento` |
| Executar ações | `-agua1`, `-agua 1`, `-soco`, `-desvio2`, `-marca-agua`, `-akaza10` |
| Abrir a [central de missões](docs/missoes.md) | `!missoes`, `!missao rank`, `!missao semanal`, `!missao retomar`, `!missoes historico` |
| Treinar ou caçar | `!treino`, `!treino grupo 1`, `!pergaminho`, `!boss` |
| Praticar em luta livre | `!luta oni1`, `!luta retomar`, `!luta reset` |

`!marca` consome um roll. `-marca agua` e `-marca-agua` mostram a técnica da marca. Antes de sortear, doar ou usar um item, o Murata verifica se pode enviar mensagens e incorporar links no canal. Se o Discord falhar depois de salvar um sorteio, consulte `!ultimo-roll` antes de tentar de novo. Um registrador continua responsável por aplicar os cargos e os atributos.

### Guia interativo

Use `!ajuda`, `!help` ou `!murata` para abrir os primeiros passos. Escolha uma seção no menu ou use os atalhos **Ficha**, **Combate** e **Missões**. Os botões **Anterior**, **Início** e **Próximo** trocam o conteúdo na mesma mensagem. Depois de cinco minutos sem interação, os controles somem e o texto permanece disponível.

O botão **Buscar** localiza um assunto ou comando sem executar o exemplo. Você também pode abrir um guia diretamente com `!ajuda doar`, `!ajuda missão semanal` ou `-ajuda akaza1`. Os exemplos acompanham o prefixo usado. Só quem abriu a ajuda pode navegar. O menu da equipe segue as permissões atuais dessa pessoa e a mensagem é visível no canal.

### Catálogos interativos

Os catálogos atualizam a mesma mensagem. Só quem abriu o painel pode trocar as abas. Clique de novo na aba selecionada para atualizar os dados. Após cinco minutos sem interação, execute o comando novamente.

- `!hablist` abre os botões **Humano**, **Oni** e **Neutra**. Cada aba separa habilidades comuns e extras. Ao lado do ID e do nome, a fração mostra vagas ocupadas e limite. 🟢 indica duas ou mais vagas, 🟡 a última, 🔴 nenhuma e ♾️ uma habilidade sem limite. Quando há cotas, confira a linha do seu grupo. A cor considera o total do servidor e as cotas disponíveis. Registros sem classificação aparecem em **Sem grupo**.
- `!maestrias [@membro]` separa as escolas de **Caçadores** e **Onis**. A aba **Progresso** mostra apenas as maestrias registradas para o personagem consultado.
- `!equipamentos` abre **Todos**. Use **Meus itens** e **Equipado** para conferir o inventário e o destaque da ficha. Os atalhos `!equipamentos meus` e `!equipamentos equipado` abrem essas abas diretamente.

### Ficha e equipamentos

Em `!criarficha`, clique em **Preencher ficha**, informe o nome e confira a prévia privada. Idade, gênero, história e imagem são opcionais. Ao confirmar, os dados ficam públicos em `!status`. Se o bot já registrou rolls ou atributos, o cadastro mantém o progresso. Use `!editarficha` para mudar os dados pessoais do personagem. As abas **Status**, **Habilidades** e **Itens** atualizam a mesma mensagem.

O status separa **Estilo de luta** de **Equipamentos**. Um jogador pode destacar um item que possui. O destaque é visual. O limite usual é um estilo ativo, ou dois para o Hashira do Som. O painel avisa se os cargos ultrapassam o limite. O bot registra o leque e as foices quando observa os respectivos cargos. O oni conserva esses itens e o uso das técnicas ao trocar de estilo. A equipe pode registrar a espada de Obanai sem depender da respiração ou do posto.

A imagem da classe tem prioridade sobre a imagem padrão do cadastro. Se o membro tiver vários cargos de classe, `!imagemstatus` altera a imagem da classe exibida em `!status`. Humano e Aluno compartilham a mesma imagem.

## Equipe do servidor

No **servidor de teste** `1442105700246491189` (`TEST_GUILD_ID`), qualquer membro pode usar todos os comandos, inclusive os administrativos. As confirmações de reset, os custos e os limites de uso continuam valendo. Sem cargo de classe, os ajustes da ficha usam os atributos de humano. VIPs e uso de slots são simulados localmente, sem alterar cargos reais.

Nesse servidor, use `!luta` mesmo sem ficha ou `!setar`. A batalha substitui apenas valores zerados por 1.000K de Vida, 30K de Velocidade e 1.000K de Fôlego ou Energia. O PVP também usa a Vida de teste se a ficha estiver zerada e o campo de vida máxima for deixado em branco. Esses valores ficam só no painel. Técnicas de qualquer classe consomem a barra exibida. A lista de habilidades inclui os atalhos de todas as classes.

O SQLite separa os dados dos jogadores pelo ID do servidor. Se usar `ALLOWED_GUILD_IDS`, inclua o servidor de teste nessa lista.

Fora do modo de teste, valem as permissões abaixo. O Murata reconhece como registrador quem tem **Gerenciar apelidos** ou o cargo `1582944150746304602` (`TEST_REGISTRAR_ROLE_ID` em `config.py`).

| Permissão do usuário | Comandos |
| --- | --- |
| Registrador | `-setar @membro vida 250`, `-setar @membro all + 10`, `!addroll @membro resp +3`, `!setinv @membro ts 2` |
| Registrador | `!setvip @membro akaza`, `!setvip @membro rui remove` |
| Registrador | `!setfamilia @membro Kamado`, `!setfamilia @membro Kamado remove` |
| Registrador | `!historico @membro vida`, `!transacoes @membro`, `!logs @registrador` |
| Registrador | `!sethab @membro 6`, `!sethab remove mundo transparente @membro`, `!habusuarios 1`, `!registrarhab @membro` |
| Registrador | `!resethab @membro [grupo]` |
| Registrador | `!setitem @membro obanai`, `!removeitem @membro obanai` |
| Registrador | `!setmaestria @membro água 2`, `!setmaestria @membro água remove` |
| Registrador | `!pvp 10`, `!pvp retomar`, `!pvp reset` |
| Gerenciar mensagens | `!sethabmax 6 15` |
| Mencionar todos | `!resetar @membro` |
| Dono do servidor | `!habsetup` e `!resetartudo` exibem o procedimento de confirmação |

O grupo de `!resethab` aceita `comuns`, `extras` ou `todas` (padrão). O registrador confere a seleção e confirma em até 90 segundos. Se a lista mudar, será preciso emitir o comando de novo. A remoção libera as vagas dos registros removidos e preserva atributos, rolls, equipamentos, maestrias e benefícios automáticos do posto. O histórico administrativo guarda cada remoção.

A equipe valida os treinos, o posto, o nível, os atributos e a vitória sobre a lenda antes de registrar o nível da maestria. `!maestrias` lista as 26 escolas e `!maestria escola` explica os aprimoramentos. Cada técnica de texto apresenta os efeitos pertinentes na mesma mensagem. Consulte [o que a missão calcula](docs/migracao.md#batalhas) antes de aplicar modificadores manualmente.

Para ajustes, `10` define o valor, `+10` soma e `- 10` subtrai. Vida, Velocidade, Fôlego, Energia e Status Extra são registrados em milhares. Para 250.000 de vida, use `250`. O ajuste `all` em `-setar` depende do cargo de classe.

**Teste de missão por painel nos demais servidores** — um registrador pode usar `-setar @membro vida 150`, `-setar @membro velocidade 30` e `-setar @membro folego 100`. O jogador abre `!luta oni1` e escolhe **Atacar** ou **Técnica**. A opção **Habilidades** mostra os golpes atualmente disponíveis. Consulte as [regras e limitações das batalhas](docs/migracao.md#batalhas).

## Organização

| Caminho | Responsabilidade |
| --- | --- |
| `main.py` | Inicialização, carregamento das extensões e tratamento de erros |
| `config.py`, `.env.example` | IDs, prefixos e variáveis de ambiente |
| `database/connection.py`, `database/migrate.py` | Conexão SQLite, transações, backup e atualização do banco |
| `database/migrations/`, `database/catalogos.py` | Definição das tabelas, índices, restrições e carga inicial dos catálogos |
| `database/repositories/` | Consultas e gravações de fichas, inventário, vínculos, habilidades, batalhas e histórico |
| `game.py`, `utils.py` | Regras compartilhadas do RPG e funções de interface do Discord |
| `cogs/ajuda/`, `cogs/ficha/` | Ajuda, ficha, imagem, ranking e navegação |
| `cogs/administracao/`, `cogs/inventario/` | Ajustes, VIP, resets, sorteios, doações e consumíveis |
| `cogs/habilidades/` | Cadastro, ocupação de slots e limites globais |
| `cogs/tecnicas/`, `cogs/batalhas/`, `cogs/missoes/` | Catálogo, guias, ornamentos, missões e PVP |
| `data/` | Textos, tabelas de sorteio, cargos e parâmetros do RPG em JSON |
| `scripts/`, `docs/`, `tests/` | Importador, documentação e testes locais |

Para criar um módulo, siga o exemplo de `cogs/ajuda/`. Cada `__init__.py` exporta `setup` do arquivo `cog.py`. Módulos com botões também têm `views.py`. As regras da luta ficam em `cogs/batalhas/combat.py`.

## Migração e testes

Confira [como importar fichas e editar os dados do RPG](docs/migracao.md). Os scripts BDFD originais estão arquivados localmente em `bdfd/` e ficam fora do Git e do pacote de distribuição. O código Python funciona sem essa pasta.

Com o ambiente virtual ativo, rode os testes locais sem token e sem conexão ao Discord.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```
