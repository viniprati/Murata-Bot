# Banco relacional do Murata

O caminho padrão é `local/murata.sqlite3`. Cada conta do Discord aparece uma vez em `usuarios`. A tabela `personagens` liga a conta ao servidor, com uma ficha por par de IDs. Se o mesmo membro joga em dois servidores, cada personagem tem atributos, inventário, vínculos e histórico próprios.

## Relações principais

```mermaid
erDiagram
    usuarios ||--o{ personagens : joga
    servidores ||--o{ personagens : abriga
    personagens ||--|| atributos : possui
    personagens ||--o| perfis : descreve
    personagens ||--o{ personagem_equipamentos : possui
    personagens ||--o{ personagem_maestrias : desenvolve
    personagens ||--o| grupos_habilidades : classifica
    personagens ||--o{ aparencias : exibe
    personagens ||--o| ultimos_rolls : guarda
    personagens ||--o{ inventarios : possui
    itens ||--o{ inventarios : identifica
    personagens ||--o{ personagem_habilidades : aprende
    habilidades ||--o{ personagem_habilidades : identifica
    servidores ||--o{ limites_habilidades : define
    habilidades ||--o{ limites_habilidades : limita
    personagens ||--o{ personagem_familias : integra
    familias ||--o{ personagem_familias : identifica
    personagens ||--o{ personagem_vips : recebe
    vips ||--o{ personagem_vips : identifica
    personagens ||--o{ personagem_respiracoes : domina
    respiracoes ||--o{ personagem_respiracoes : identifica
    respiracoes ||--o{ formas : inclui
    personagens ||--o{ personagem_kekkijutsus : domina
    kekkijutsus ||--o{ personagem_kekkijutsus : identifica
    kekkijutsus ||--o{ tecnicas : inclui
    servidores ||--o{ batalhas : abriga
    batalhas ||--o| missoes : detalha
    batalhas ||--o{ participantes_batalha : inclui
    personagens o|--o{ participantes_batalha : participa
    participantes_batalha ||--o{ usos_batalha : acompanha
```

- **1:1** — `atributos` usa o ID do personagem como chave primária. Vida, Fôlego, Pontos e os demais valores são colunas inteiras. O último roll ocupa uma linha opcional com os dados do resultado.
- **1:N** — cada aparência identifica uma classe. Uma respiração pode ter várias formas e um kekkijutsu pode ter várias técnicas.
- **N:N** — por exemplo, uma ficha pode ter Kamado e Tomioka e vários personagens podem ter Kamado. A chave composta de `personagem_familias` impede registrar a mesma família duas vezes na mesma ficha. Em `inventarios`, a própria relação entre o personagem e o item armazena a quantidade. Rolls e consumíveis usam o mesmo catálogo.
- **Batalhas** — cada participante de um painel ativo aponta para um personagem do servidor ou guarda o nome de um NPC. A vida e as recargas valem para aquela batalha. Ao encerrar o painel, o banco remove os participantes e contadores por cascata. O histórico administrativo e as movimentações de itens permanecem.

O bot ativa chaves estrangeiras e o modo WAL ao abrir o arquivo. Cada operação que altera dados roda em uma transação. Uma doação debita a origem, credita o destino e registra uma única movimentação. Se uma etapa falhar, o SQLite desfaz as alterações da operação.

## Comandos e registros

Qualquer jogador pode consultar `!familias` e `!status`. Os comandos da tabela exigem [acesso de registrador](../README.md#equipe-do-servidor) e respondem no canal de uso. Para consultar o histórico da equipe, prefira um canal privado.

| Comando | Resultado |
| --- | --- |
| `!setfamilia @membro Kamado` | Registra uma família confirmada pela equipe |
| `!setfamilia @membro Kamado remove` | Desvincula apenas essa família |
| `!historico @membro [campo] [pagina]` | Mostra alterações administrativas recebidas, com valor anterior e novo. Exemplo de filtro em `!historico @membro vida 2` |
| `!logs @registrador [pagina]` | Lista as ações de um responsável, incluindo ajustes do servidor |
| `!transacoes @membro [pagina]` | Mostra entradas e saídas de rolls e consumíveis, incluindo doações, usos e ajustes |

Cada página mostra até dez registros em ordem do mais recente ao mais antigo, com horário em UTC. `logs_administrativos` guarda o responsável, o comando e o campo alterado. `transacoes` guarda origem, destino, item e quantidade. Quando uma ponta é o sistema, o ID correspondente fica vazio. A migração e a importação estabelecem os saldos de partida. O histórico começa com as operações seguintes.

Os sorteios continuam sob conferência da equipe. A ficha sincroniza respirações, kekkijutsus e VIPs com os cargos ao abrir a aba de status e quando o Discord informa mudanças de cargo de um personagem cadastrado. O bot também acompanha os cargos de equipamentos e as concessões automáticas do Superior 1. Os registradores usam `!setvip` para conceder ou retirar o cargo com os respectivos benefícios.

## Atualização do SQLite

A versão atual do esquema é **5**. O Python precisa estar ligado ao SQLite 3.37 ou superior. Confira a versão local com `python -c "import sqlite3; print(sqlite3.sqlite_version)"`.

1. Pare a versão anterior do bot. Confira `DATABASE_PATH` e garanta espaço para uma cópia do arquivo no mesmo diretório.
2. Inicie a nova versão com `python main.py`. Se o banco estiver vazio, o Murata cria as tabelas. Se encontrar o modelo antigo com `players`, `skills`, `limits` e `panels`, ele salva uma cópia com nome semelhante a `murata.sqlite3.antes-xxxx.sqlite3` antes de converter os dados.
3. O Murata recria as fichas, os vínculos, os limites e os painéis ativos. Compara as fichas e os painéis lidos com os originais e verifica as chaves estrangeiras antes de confirmar a transação. Uma falha reverte a conversão. Guarde o backup até conferir os dados em `!status`, `!inv` e `!habilidades`.
4. Se precisar voltar à versão anterior, pare o bot, guarde o banco atualizado e aponte `DATABASE_PATH` da versão anterior para uma cópia do backup. Mudanças feitas depois da atualização existem apenas no banco atualizado.

Reiniciar uma instalação atualizada mantém os dados e a versão. As instruções SQL ficam em [database/migrations](../database/migrations/). Para conferir um arquivo com um cliente SQLite, execute as três consultas abaixo. Os resultados esperados são a versão 5, nenhuma linha de violação e `ok`, respectivamente.

```sql
PRAGMA user_version;
PRAGMA foreign_key_check;
PRAGMA integrity_check;
```

### Atualização da versão 4 para a 5

A migração adiciona o perfil opcional, as maestrias e os equipamentos por personagem. O inventário de consumíveis continua separado. Um índice único permite destacar um equipamento por vez. As revisões de perfil e habilidades impedem que confirmações antigas sobrescrevam dados mais recentes.

Apenas os valores padrão conhecidos das habilidades mudam. Os ajustes por servidor de `limites_habilidades` têm prioridade. O campo `sem_limite` distingue vagas ilimitadas de um máximo explícito igual a zero. Quem estiver acima do limite mantém a habilidade. Novas atribuições dependem de vagas.

A visão `habilidades_efetivas` reúne as atribuições manuais e as automáticas sem duplicar titulares. O bot atualiza os grupos de vagas conforme observa os cargos. A consulta de vagas e novas atribuições com cota também verificam os titulares disponíveis no cache do servidor. Registros antigos sem classificação entram na contagem total. A equipe deve conferir os cargos desses membros antes de preencher as últimas vagas de um grupo.

### Atualização da versão 5 para a 6

A [central de missões](missoes.md) usa `progresso_missoes`, `historico_missoes` e `espolios` por personagem. Os horários de disponibilidade são segundos Unix. A tabela `canais_missoes` guarda os ajustes de cada servidor. As lutas já abertas continuam válidas e seguem sem prêmios automáticos.

As tabelas `expedicoes` e `etapas_missao` preservam o vínculo da missão com a batalha. Ao finalizar, o bot grava o resultado e as recompensas e remove o painel na mesma transação. O cancelamento da semanal também registra a penalidade. O banco guarda os treinos em `treinos` e as caças em `cacas` e `equipe_caca`. Os convites de grupo que ainda não começaram expiram em cinco minutos.

## Catálogos e configuração

Os arquivos em `data/` mantêm conteúdo e parâmetros do RPG, como mensagens, chances e requisitos de cargo. As fichas e os painéis ficam em tabelas SQLite. O [importador de dados do BDFD](migracao.md) aceita JSON como formato de entrada.

[database/catalogos.py](../database/catalogos.py) adiciona entradas ausentes ao abrir o banco. Os IDs de cargos de VIPs vêm de `config.py`. Para respirações e kekkijutsus, o primeiro cargo de `requires[0].roles` da categoria identifica a escola. Os demais podem dar acesso ao comando sem registrar domínio na ficha.

O combate automático consulta `golpes_luta`. Valores existentes desse catálogo são preservados na reinicialização. Para distribuir uma mudança, crie o próximo arquivo SQL numerado em `database/migrations/` e atualize os valores iniciais correspondentes. Mantenha os arquivos de versões anteriores intactos. O carregador aplica os scripts pendentes em ordem de número e controla a versão com `PRAGMA user_version`.
