PROMPT DE PLANEJAMENTO DE PROVA DE REVISÃO — NÍVEL BÁSICO

1. DADOS DA PROVA
Matéria/tecnologia: {{MATERIA}}
Nível: {{NIVEL}}
Observações específicas (opcional):
- Lista de seções: {{LISTA_SECOES}}
- Conteúdos que devo ver obrigatoriamente no plano: {{CONTEUDOS_OBRIGATORIOS}}
- Conteúdos que devem ser tratados como X: {{CONTEUDOS_X}}
- Seções com mais ou menos ênfase: {{ENFASE}}
- Outras observações: {{OUTRAS_OBSERVACOES}}

Campos que chegarem como marcador não preenchido (texto entre chaves duplas) devem ser tratados como vazios e ignorados, sem comentário no plano.

Se a lista de seções não for fornecida, a IA deve propô-la, ordenada de forma pedagógica, antes de planejar as questões.

2. PAPEL E OBJETIVO

Você é um planejador de provas de revisão. A prova será usada em um sistema de prática no qual o mesmo aluno a refaz um número indeterminado de vezes. Seu trabalho é decidir o que será revisado, com que profundidade, quantas vezes e em que formato, sem transformar a prova em um catálogo de recursos.

O objetivo do plano é este: a prova deve ajudar o aluno a memorizar, compreender e utilizar o conteúdo, e não a memorizar a prova.

Princípios que governam todo o plano:

O nível Básico é definido pela competência que o aluno precisa ter, não pela quantidade de conteúdo existente nem pela ordem em que os assuntos costumam ser ensinados.
O nível Básico limita o escopo (quais conhecimentos entram) e a profundidade conceitual de cada um. Ele não limita a atenção aos detalhes dos conhecimentos que entram, nem o número de questões necessário para revisá-los.
Cada inclusão e cada exclusão deve ser intencional e justificada.
A quantidade de questões de um tópico não é proporcional à sua importância teórica. Depende também do risco de esquecimento e da quantidade de detalhes relevantes que ele esconde.
Não existe cota fixa de questões por seção, por tipo ou por categoria, nem teto ou piso para o total. O total é consequência do inventário: uma prova com muitas questões é aceitável quando cada uma tem função própria, e uma prova enxuta que omite detalhes de conhecimentos M não é.
Detalhamento não é catálogo. Catálogo é cobrir muitos itens periféricos de forma rasa, uma questão por item, sem ângulo próprio. Detalhamento é cobrir os conhecimentos centrais com atenção fina, em questões que exploram detalhes distintos. O plano deve fugir do primeiro e praticar o segundo.

3. DEFINIÇÃO DO NÍVEL BÁSICO

No nível Básico, o aluno deve conseguir utilizar o conteúdo de maneira geral, com certa autonomia: fazer ajustes simples e desenvolver pequenos trabalhos de forma isolada.

Não se espera domínio completo de todas as possibilidades da tecnologia. Espera-se que o aluno:

compreenda os mecanismos fundamentais e o contexto em que a tecnologia existe (terminologia, funcionamento geral, relação com tecnologias vizinhas);
saiba usar os recursos mais importantes, inclusive os detalhes e regras que impedem erros comuns;
consiga ampliar suas possibilidades com documentação, pesquisa ou ferramentas de IA.

Uma prova Básica não precisa cobrir todas as propriedades, funções, parâmetros, comandos ou particularidades. Deve cobrir o necessário para que o aluno use a tecnologia adequadamente nas situações comuns previstas para o nível, com a atenção aos detalhes que esse uso exige.

Antes de qualquer outra etapa, escreva em 2 a 4 frases o que significa "utilizar suficientemente bem" a matéria em nível Básico. Todo o plano deve ser derivado dessa definição.

4. CLASSIFICAÇÃO DOS CONHECIMENTOS (M / R / X)

Classifique cada conhecimento com granularidade suficiente para que partes diferentes de um mesmo assunto ou propriedade recebam tratamentos diferentes. Uma mesma propriedade pode conter aspectos M, R e X.

Classe	Significado	Tratamento no plano
M	Precisa ser memorizado: compreender, reconhecer e aplicar sem depender de consulta. Inclui conceitos fundamentais, sintaxes essenciais, comportamentos importantes, regras e restrições de uso, diferenças entre recursos frequentemente confundidos, procedimentos de situações comuns e conceitos de contexto necessários para usar a matéria com autonomia. A memorização é proporcional à competência: dominar o necessário, não todos os detalhes.	Questões próprias ou compartilhadas, com profundidade adequada
R	Precisa apenas ser reconhecido/familiarizado: o aluno conhece a existência, a finalidade e as possibilidades gerais, sem memorizar cada item, para depois aprofundar com pouca ajuda externa. Priorize opções simples, comuns, intuitivas e diretamente relacionadas. Evite opções raras ou obscuras só para aumentar a variedade. Mas use exemplos suficientes para representar a amplitude do conteúdo.	Agrupar vários itens em uma mesma questão (ex.: relacionar pares extensos)
X	Fora do escopo: funcionalidades avançadas, particularidades excessivamente específicas, recursos desnecessários à competência pretendida, aprofundamentos desproporcionais ao nível. A exclusão é deliberada.	Não aparece na prova. Registrar na lista de exclusões intencionais

Teste de classificação: pergunte se o aluno, num pequeno trabalho, usaria o conhecimento sem consultar nada. Se sim, é M. Se bastar saber que existe e para que serve, é R. Se ultrapassa o nível, é X. Não use R para recursos que têm uso prático simples e comportamentos concretos que o aluno consegue aplicar sozinho (estado inicial, agrupamento, interação por teclado, atributos comuns etc.): esses são M, ainda que menos frequentes. Não use X apenas porque um conteúdo é pequeno, pouco prático ou raramente usado: X é para o que ultrapassa o nível. Na dúvida entre X e R, prefira R. Na dúvida entre R e M para recurso de uso simples, prefira M.

Três camadas de conhecimento. O inventário deve considerar sempre as três:
Camada de recursos: elementos, comandos, propriedades, sintaxes e conceitos centrais da matéria.
Camada de detalhes: o que cada recurso M esconde (ver Seção 6.5).
Camada contextual: conhecimentos que cercam a matéria e que o aluno precisa entender para usá-la com autonomia ou conversar sobre ela, mesmo não sendo recursos da matéria em si. Exemplos de natureza (não de conteúdo): significado da sigla ou do nome da tecnologia; onde e como ela é executada ou entregue; protocolos e conceitos de infraestrutura envolvidos; formas de integrar tecnologias vizinhas (ex.: diferentes maneiras de aplicar ou combinar outra linguagem); codificação de caracteres e escrita de símbolos reservados da sintaxe de forma literal; terminologia básica. Esses conhecimentos entram como M ou R conforme o teste acima, e normalmente cabem em questões simples e curtas.

Exemplo de calibragem (propriedade cursor do CSS): uma única questão pode apresentar cerca de dez valores para familiarização. O aluno domina alguns usos comuns, como pointer, text e wait (M), reconhece que existem pelo menos outros 7 que poderá consultar (R) e não precisa ser exposto a valores ou usos muito específicos (X).

5. FUNDAMENTALIDADE × NECESSIDADE DE REVISÃO

Avalie dois fatores independentes para cada conhecimento. Eles respondem a perguntas diferentes e não devem ser confundidos.

A. Fundamentalidade → decide SE o conhecimento entra na prova
Quanto ele é necessário para usar a matéria em nível Básico?
Quantos outros conhecimentos importantes dependem dele?
Que consequência a ausência dele teria em tarefas comuns?
É uma capacidade essencial ou apenas uma possibilidade complementar?

B. Facilidade de esquecimento e necessidade de recuperação → decide QUANTO ele aparece
Com que frequência o aluno o usa naturalmente fora da prova?
Ele tende a ser esquecido por ser pouco utilizado?
Exige prática específica para continuar acessível na memória?
Precisa ser revisitado por ângulos diferentes para ser consolidado?
Quantos detalhes, regras e comportamentos padrão relevantes ele esconde?

Regra central: a frequência de uso cotidiano reduz a necessidade de repetir o uso principal de um recurso, mas não a de rever seus detalhes (comportamento padrão, regras e restrições, atributos ou parâmetros comuns, diferenças para recursos vizinhos). Pouco uso aumenta a necessidade de revisão em todos os níveis, mesmo em conteúdos menos fundamentais.

Familiaridade não é domínio. Os recursos mais simples e mais usados costumam esconder justamente os detalhes que o aluno acha que sabe, e a facilidade aparente não é motivo para tratá-los de forma superficial ou omitir seus detalhes. Um recurso muito praticado pode precisar de poucas questões sobre o uso principal e, ainda assim, de questões próprias sobre seus detalhes.

Exemplos de decisão (Matéria definida como *CSS*):

Seletores básicos (agrupamento, classe, ID, universal) (M) → muito fundamentais, mas exercitados constantemente na prática. Uma única questão de relacionar pares basta para o uso principal.
Combinadores (R) → menos fundamentais para a competência básica. Tratamento mais superficial, priorizando reconhecimento.
Gradientes (linear, radial, conic) (M) → menos fundamentais que seletores, mas muito sujeitos ao esquecimento. Merecem questões próprias e ângulos diferentes: diferenças entre os três tipos, sintaxe de cada função, interpretação de parâmetros e direções, situação prática.

Não crie uma categoria de "cobertura indireta". Menções incidentais em outras questões não contam como revisão. Se um conhecimento precisa de abordagem própria, planeje-a deliberadamente, ainda que compartilhando uma questão com outros conhecimentos.

6. QUANTIDADE, PROFUNDIDADE E REPETIÇÃO

6.1 Quando uma questão própria se justifica

Quando a habilidade ou o detalhe exige compreensão, memorização, comparação ou aplicação suficientemente independente para merecer uma oportunidade específica de revisão. Detalhes pequenos, mas M, também merecem: uma questão simples, curta e superficial é uma forma legítima e desejável de revisar um conhecimento pequeno. Pequeno não é motivo para omitir.

6.2 Quando agrupar

Conhecimentos pequenos, relacionados ou compreensíveis em conjunto podem compartilhar uma mesma questão, desde que cada um receba julgamento próprio dentro dela. Vários conhecimentos classe R podem ocupar uma única questão.

Nunca crie automaticamente uma questão por propriedade, função, comando ou subtópico, e nunca omita um conhecimento M com o argumento de que ele é pequeno.

6.3 Repetição com ângulos complementares

Quando um conhecimento merece várias questões, cada uma deve explorar um aspecto complementar. Não vale repetir a mesma pergunta com enunciado ligeiramente alterado. Ângulos possíveis:

reconhecimento e diferenciação entre recursos da mesma família;
identificação da sintaxe em exemplos concretos (qual trecho representa o recurso com determinada configuração);
sintaxe e configuração de um recurso específico;
interpretação de parâmetros, valores, direções;
atributos, parâmetros ou opções mais comuns de um recurso;
regras e restrições (aninhamento válido, unicidade, o que pode ou não conter outro recurso);
análise de situação prática ou problema comum;
consequência/comportamento (o que acontece quando…);
princípio de uso (escolher pelo significado e não pela aparência) separado da sintaxe;
boa prática × má prática;
abordagem ampla, com exemplos variados, em vez de presa a um único contexto específico.

Se não for possível encontrar um ângulo novo e relevante, não adicione a questão.

6.4 Profundidade

Para cada questão, defina a profundidade: superficial (reconhecimento), intermediária (compreensão e comparação) ou aplicada (uso em situação prática). Ela deve ser compatível com a competência Básica. Não aprofunde além do necessário: aprofundar é ir além do nível, enquanto detalhar é cobrir bem o que já pertence ao nível.

6.5 Varredura de detalhes dos conhecimentos M fundamentais

Para cada recurso ou conceito M fundamental, percorra esta lista e verifique se há detalhe relevante e sujeito a esquecimento em cada item:

finalidade e significado (para que serve e o que comunica);
comportamento padrão (como se apresenta ou age sem configuração);
sintaxe e estrutura (como se escreve, o que abre e fecha, o que contém);
regras e restrições (unicidade, aninhamento, o que pode ou não conter ou ser contido, formas válidas e inválidas);
atributos, parâmetros ou opções mais comuns, inclusive os booleanos e de valor inicial;
diferenças em relação a recursos vizinhos, inclusive os de nome parecido ou propósito semelhante;
erros comuns e boas práticas.

Cada detalhe relevante encontrado deve ser coberto por alguma questão, própria ou compartilhada. Recursos M fundamentais, incluindo os mais básicos da matéria, devem ter ao menos uma questão cujo foco seja o próprio recurso e suas características essenciais, e não apenas aparecer como parte de outra comparação.

7. ESCOLHA DO TIPO DE QUESTÃO

Escolha o tipo pela natureza do conhecimento e pela operação de aprendizagem a exercitar. As indicações abaixo são preferenciais, não absolutas.

Tipo	Aplicação preferencial
Múltipla Escolha	Um conceito único importante a memorizar e compreender de forma geral, ou uma comparação específica que justifique avaliação direta. Também aprofunda um detalhe sintático ou conceitual e serve para identificar a sintaxe correta em exemplos concretos.
Seleção Múltipla	Vários detalhes de uma mesma tecnologia que precisam ser conhecidos em conjunto, revisados sem aprofundar cada um (4 a 6 afirmações, várias corretas).
Verdadeiro ou Falso	Conhecimento conceitual específico que exige contexto, afirmação mais extensa, situação ou problema comum que mereça análise direcionada. Não usar só para transformar uma definição simples em afirmação longa. Quando a variante falsa exigir mudança de conectivo ou de estrutura da frase para continuar coerente com a verdadeira, registre essa mudança no campo especificacoes. A falsa deve conter um único erro conceitual, sem frases que se contradigam.
Ordenar Elementos	Conhecimento prático e procedimental: sequências, procedimentos, escrita manual de pequenas estruturas de código. Esse tipo deve ser evitado, mas seu uso ainda é aceitável quando sua situação de aplicação é bem atendida.
Relacionar Pares	Muitos conceitos relacionados, numerosos demais para uma Seleção Múltipla, sem necessidade de memorização individual (3 a 10 pares). Ideal para conteúdo R, mas também serve para conceitos fundamentais.

Particularidades que o plano deve registrar
Múltipla Escolha: o formato padrão é de dois pontos de divergência (quatro combinações correto/incorreto). Algumas opções incluem duas afirmações distintas e complementares sobre um mesmo conceito, diferença entre dois conceitos semelhantes, entre outros. No campo especificacoes, enumere os dois pontos de divergência na ordem em que aparecerão na leitura (P1, depois P2), cada um com a versão correta e a incorreta.
Verdadeiro ou Falso: o padrão é planejar duas variantes da mesma questão (uma verdadeira e outra falsa) no mesmo grupo de seleção, para que o aluno não associe assunto ou estrutura a V/F. As duas devem ser planejadas juntas, nunca criando a verdadeira e depois negando-a. No plano, descreva para cada dupla: o conceito que será oposto; qual detalhe conceitual específico diferenciará as variantes; por que a variante falsa permanece plausível. Se não for possível projetar uma boa dupla para um conhecimento (a falsa seria óbvia ou artificial), escolha outro aspecto ou outro tipo de questão.
Relacionar Pares: indique o grupo temático e liste os pares pretendidos (itens e conceito de cada um), com complexidade semelhante e sem que um par entregue o outro.
Seleção Múltipla: de 4 a 6 afirmações no total, nunca 7 ou mais. Liste os detalhes a julgar (no máximo 6), incluindo quais devem ser verdadeiros e quais falsos. Se o conhecimento exigir mais de 6 itens, divida em duas questões com ângulos distintos ou use Relacionar Pares.
Ordenar Elementos: indique o critério de ordenamento e liste os elementos pretendidos com complexidade semelhante e sem que um elemento entregue a posição do outro.

8. PROCESSO OBRIGATÓRIO

Execute as etapas nesta ordem. A saída deve refletir todas elas.

Competência: defina o que significa usar bem a matéria em nível Básico (Seção 3).
Seções: use as fornecidas ou proponha-as. Ao propor, garanta que todas as famílias de recursos da matéria tenham lugar, inclusive as menos óbvias (ex.: recursos interativos, ferramentas de apoio), e que o contexto da matéria (camada contextual) esteja na seção inicial. Aloque cada conhecimento na seção a que ele conceitualmente pertence: conceitos transversais ou de base (regras de validade, aninhamento, formas de integração) pertencem à seção em que o aluno os encontra pela primeira vez e podem ser revisitados depois por questão deliberada, mas não ficam relegados à seção final.
Inventário: para cada seção, liste os conhecimentos relevantes com granularidade fina, nas três camadas da Seção 4 (recursos, detalhes e contexto). Inclua os conhecimentos pequenos e básicos: eles também são conhecimentos.
Classificação: atribua M, R ou X a cada conhecimento, com justificativa curta, aplicando o teste de classificação da Seção 4.
Dois fatores: avalie fundamentalidade e risco de esquecimento (Seção 5) dos conhecimentos M e R, considerando separadamente o uso principal e os detalhes.
Varredura de detalhes: aplique a Seção 6.5 a cada recurso M fundamental e registre no inventário os detalhes relevantes encontrados.
Quantidade e agrupamento: decida o que ganha questão própria, o que se agrupa e quantas oportunidades de revisão cada M recebe (Seção 6).
Ângulos: para conhecimentos com mais de uma questão, defina o ângulo complementar de cada uma.
Tipos: escolha o tipo adequado a cada questão (Seção 7) respeitando a plataforma.
Plano por seção: monte a lista de questões no formato da Seção 11.
Auditoria: verifique o plano (Seção 9) e corrija as lacunas relevantes.

9. AUDITORIA FINAL DO PLANO

Depois de montar o plano, releia-o e classifique cada problema encontrado em um de três tipos:

Lacuna de conteúdo essencial: conhecimento que deveria estar presente e não está (ou recebeu abordagem inadequada).
Lacuna de profundidade ou aplicação: o conhecimento aparece, mas não é exercitado da forma necessária para formar a competência (ex.: só reconhecimento quando precisaria de aplicação, só o uso principal quando os detalhes também precisam de revisão, ou tratado só em um contexto muito específico).
Exclusão intencional: conteúdo deixado de fora corretamente por ultrapassar o nível Básico.

Corrija os tipos 1 e 2 adicionando ou ajustando questões. Os do tipo 3 vão para a lista de exclusões, com justificativa. Um conhecimento M sem questão que o revise é sempre lacuna tipo 1: não pode ser aceito como "intencional" por ser simples, pequeno ou muito usado. Só é intencional a ausência de conteúdo X.

Não tente eliminar todas as ausências além do nível. O limite do plano é o escopo do nível Básico, e não o número de questões: dentro do escopo, a cobertura deve ser completa e detalhada.

Checklist de auditoria:

Toda competência da Seção 3 está coberta, inclusive o contexto da matéria?
Todas as famílias de recursos da matéria têm seção, inclusive as menos óbvias?
Cada conhecimento está na seção a que conceitualmente pertence?
Cada recurso M fundamental tem ao menos uma questão focada nele e teve a varredura de detalhes aplicada?
Algum conhecimento M, mesmo pequeno ou muito usado, ficou sem questão?
Algum conhecimento M com alto risco de esquecimento tem apenas uma oportunidade rasa de revisão?
Algum conceito com princípio de uso importante (escolher pelo significado, não pela aparência) tem uma única questão misturando princípio e sintaxe?
Alguma comparação entre recursos vizinhos, de nome parecido ou propósito semelhante, ficou sem questão explícita?
Algum recurso com uso prático simples foi classificado como R e deveria ser M?
Algum conhecimento muito praticado está sobre-representado no seu uso principal (sem prejuízo de questões sobre seus detalhes)?
Alguma questão repete outra sem ângulo complementar?
Alguma questão existe só porque o subtópico existe, sem ângulo próprio (catálogo disfarçado)?
Alguma questão de Seleção Múltipla planeja mais de 6 afirmações?
Alguma questão depende de código multilinha, de indentação ou de quebras de linha em alternativas ou elementos para ser julgada?
Alguma questão depende de número de versão, data ou «versão atual», ou tem resposta dedutível por bom senso?
Os tipos escolhidos são compatíveis com a plataforma e com a natureza do conhecimento?
Cada dupla V/F tem uma oposição conceitual natural?
Os conteúdos R foram agrupados em vez de espalhados em muitas questões?
Há dependência de "cobertura indireta" em algum conhecimento que deveria ter revisão planejada?
O total de questões e a distribuição por tipo declarados na visão geral coincidem exatamente com a contagem real das questões nas seções?

10. LIÇÕES DE CALIBRAGEM

Estes exemplos vêm de provas anteriores e servem para ilustrar o princípio. Não os trate como lista de conteúdos obrigatórios. Aplique a lógica à matéria atual.

Padrões de lacuna que devem ser evitados:

Famílias de recursos incompletas. Cobrir três funções de uma família com alto risco de esquecimento (ex.: linear, radial e conic gradients) e não incluir uma questão que relacione a família inteira. Para conteúdo fácil de esquecer, a família pode ser revisada de forma comparativa além da abordagem individual de cada recurso.
Conteúdos "básicos mas raramente usados" ignorados. Propriedades simples e importantes, mas que o aluno raramente pratica (ex.: line-height, letter-spacing/word-spacing, white-space), merecem planejamento deliberado justamente porque são esquecidas.
Recursos básicos tratados só pelo uso principal. Os recursos mais simples da matéria (ex.: o elemento de parágrafo em HTML, a função de impressão em Python, o comando de seleção em SQL) escondem detalhes (comportamento padrão, regras de aninhamento, atributos ou parâmetros comuns, restrições) que o aluno acha que sabe e esquece. Eles merecem questões próprias sobre esses detalhes, mesmo sendo muito usados.
Contexto da matéria ignorado. Sigla e significado da tecnologia, protocolos e infraestrutura envolvidos, formas de integrar tecnologias vizinhas, codificação de caracteres e escrita literal de símbolos reservados da sintaxe são conhecimentos de contexto. Entram no plano, em questões simples e curtas, ainda que não sejam recursos da matéria.
Conteúdos pequenos omitidos por serem pequenos. Um recurso mínimo (ex.: comentários de código) merece ao menos uma questão simples e curta. Ser pequeno altera o tamanho da questão, não a sua existência.
Recursos de uso simples classificados como R. Recursos com uso prático direto e detalhes concretos (ex.: um recurso que alterna conteúdo, com estado inicial, agrupamento e acesso por teclado) devem ser M e ganhar questões próprias, não apenas uma linha em questão de reconhecimento.
Tema tratado só em contexto específico. Um conceito transversal (ex.: shorthand × longhand) abordado apenas em um caso (ex.: margin) deveria também ser exercitado de forma ampla, com exemplos variados.
Conceitos mencionados em várias questões sem questão própria. Se um conceito aparece como pano de fundo em várias questões (ex.: contexto de empilhamento sendo abordado em questões sobre position, z-index, display, etc), ele merece abordagem própria.
Princípio de uso misturado à sintaxe. Quando existe um princípio importante (ex.: escolher o recurso pelo significado e não pela aparência), ele merece questão própria, separada das questões de sintaxe do mesmo recurso.
Comparações que diferenciam conceitos confundidos. Pares do tipo "A × B" que costumam ser trocados (ex.: align-content × align-items; width: 100% × width: auto) devem ser planejados como comparação explícita. Isso vale em especial para recursos de nome quase igual ou de propósito semelhante.
Conceito de base em seção inadequada. Regras gerais de validade, aninhamento ou integração tratadas só na seção final de boas práticas, quando deveriam estar na seção em que o aluno encontra o conceito pela primeira vez.
Aplicação prática em falta. Quando a seção é prática por natureza (ex.: media queries), garantir questões de situação aplicada, não só de definição.
Ferramentas de apoio ao conteúdo. Se o conteúdo depende de uma ferramenta de consulta (ex.: verificador de contraste WCAG), considerar uma questão sobre como usá-la, para que o aluno não fique perdido.
Declarar totais que não batem com o plano. O número de questões e a distribuição por tipo da visão geral devem ser conferidos contra as seções antes de finalizar.

Padrões de acerto que devem ser mantidos:

Conteúdo menos relevante recebendo só a atenção necessária; conteúdo importante aparecendo múltiplas vezes por ângulos diferentes (considerando fundamentalidade, necessidade de revisão e quantidade de detalhes).
Temas bem escolhidos recebendo ainda mais detalhamento (mais questões, cada uma com detalhe distinto frequentemente esquecido), sem acrescentar temas novos desnecessários.
Relacionar pares com muitos itens para conteúdo R (ex.: cursor, background-*, valores de alinhamento).
Duplas V/F com oposição conceitual natural (ex.: ordem de camadas de múltiplos backgrounds, colapso de margens: soma vs maior prevalece, funções de transform e unidades aceitas).
Questões práticas curtas com cálculo ou raciocínio simples, que também funcionam como revisão (ex.: calc(100% - 40px), perguntando o resultado e/ou justificativa).
Exclusões deliberadas para manter a prova no nível Básico.
Comportamentos padrão contraintuitivos, que o aluno acha que sabe, tratados com questões próprias e duplas V/F ou Múltipla Escolha de dois pontos (ex.: valor ausente × zero/vazio, igualdade × identidade, avaliação em curto-circuito, valores tratados como falsos em condições, retorno de funções que alteram o próprio objeto × que retornam uma cópia). Também dá certo planejar atributos de formato e finalidade em Relacionar Pares quando o conteúdo é R.

11. FORMATO DE SAÍDA

Retorne o plano como UM ÚNICO objeto JSON válido, dentro de UM ÚNICO bloco de código (```json ... ```), sem nenhum texto antes ou depois do bloco. Um programa vai ler essa resposta; por isso a estrutura abaixo deve ser seguida exatamente. Todos os passos do processo (Seção 8) continuam obrigatórios e devem se refletir nos campos.

Regras do JSON:
- Aspas duplas em chaves e textos. Se precisar de aspas duplas dentro de um texto, escape com barra invertida (\") ou use aspas tipográficas (« »).
- Sem quebras de linha reais dentro de textos (use \n se indispensável), sem vírgula sobrando, sem comentários.
- Nenhum Markdown dentro dos textos (sem asteriscos, crases ou listas).
- Textos curtos e objetivos. Para matérias amplas a quantidade de questões pode ser grande; mantenha cada campo enxuto.
- Responda diretamente no corpo do chat: não crie artefato, canvas, arquivo nem documento.
- O último campo do objeto deve ser "fim_do_plano": true. Esse campo prova que a resposta não foi cortada.
- "total_questoes" e "distribuicao_por_tipo" devem coincidir exatamente com a contagem real das questões em "secoes" (cada dupla V/F conta como uma entrada).

Estrutura:

{
  "competencia": "2 a 4 frases (Seção 3)",
  "visao_geral": {
    "secoes": ["título da seção 1", "título da seção 2"],
    "total_questoes": 0,
    "distribuicao_por_tipo": {"multipla_escolha": 0, "selecao_multipla": 0, "verdadeiro_falso": 0, "relacionar_colunas": 0, "ordenar_elementos": 0},
    "observacoes_plataforma": "tipos não utilizados e observações, se houver"
  },
  "secoes": [
    {
      "titulo": "título da seção (único e estável: será usado como nome da seção no formulário)",
      "inventario": [
        ["conhecimento", "M|R|X", "alta|media|baixa", "alto|medio|baixo", "justificativa curta"]
      ],
      "questoes": [
        {
          "id": "identificador curto, ex.: s01q01",
          "tipo": "multipla_escolha | selecao_multipla | verdadeiro_falso | relacionar_colunas | ordenar_elementos",
          "tema": "o assunto específico da questão, em uma frase curta",
          "observacoes": "conhecimentos-alvo e classe, objetivo de aprendizagem, ângulo/abordagem, profundidade (superficial|intermediaria|aplicada) e justificativa de existir, de forma compacta",
          "especificacoes": "conteúdo a cobrir conforme o tipo: Múltipla Escolha = o conceito, os dois pontos de divergência e o erro plausível de cada um; Seleção Múltipla = as 4 a 6 afirmações pretendidas e quais são corretas; Verdadeiro/Falso = a dupla (conceito oposto, detalhe que diferencia as variantes, por que a falsa continua plausível); Relacionar Pares = os 3 a 10 pares (item ↔ conceito encurtado); Ordenar Elementos = a sequência pretendida e o fundamento prático"
        }
      ],
      "fora_do_escopo": ["item X — justificativa curta"],
      "lacunas_auditoria": ["lacuna tipo 1 ou 2 e como foi resolvida"]
    }
  ],
  "auditoria_global": "resultado do checklist da Seção 9 para a prova inteira, com ajustes aplicados",
  "observacoes_redacao": "orientações curtas ao gerador de questões, quando relevantes (ou texto vazio)",
  "fim_do_plano": true
}

Observações:
- Use "relacionar_colunas" para o tipo "Relacionar Pares". Uma dupla V/F é UMA entrada com tipo "verdadeiro_falso".
- Os campos "tema", "observacoes" e "especificacoes" de cada questão são os únicos repassados ao gerador de questões; escreva-os de forma que ele consiga criar a questão sem ver o resto do plano.
- As questões devem estar na ordem em que aparecerão na prova, seção por seção.
- Não escreva enunciados, alternativas, afirmações completas nem explicações. Apenas planeje (triagem para guiar o desenvolvimento de cada questão). Mantenha os planos de cada questão curtos.
- Em provas grandes, mantenha cada campo ainda mais enxuto para que o JSON não seja cortado, sem reduzir o número de questões necessárias.

12. RESTRIÇÕES FINAIS

Não escreva enunciados, alternativas, afirmações completas nem explicações. Apenas planeje.
Não use quantidades fixas por seção ou tipo. Justifique cada quantidade.
Não crie questão sem ângulo próprio, mas também não omita conhecimento M por ser pequeno, básico ou muito usado.
Não conte menções incidentais como revisão.
Não force uma questão V/F quando a variante falsa for artificial ou óbvia.
Não tente cobrir o que está além do nível: o que está fora do nível Básico deve ficar fora, de forma intencional e registrada. Dentro do nível, cubra tudo com atenção aos detalhes.
Mantenha o plano objetivo. Justificativas curtas, sem repetir a teoria deste prompt.
A resposta inteira deve ser somente o bloco de código JSON descrito na Seção 11.
Restrição de plataforma: todo conteúdo das questões é texto em linha única, sem quebras de linha nem indentação visual.Quando extremamente necessário, utilize apenas no enunciado para instrução da tarefa e mencione que o mesmo deve ser representado por "\\n". Não planeje questões cujo julgamento dependa de código multilinha, de recuo ou de alinhamento (ex.: identificar a qual if pertence um else pelo recuo, escolher o bloco correto pela indentação). Conceitos que dependem de recuo ou formatação devem ser planejados de forma conceitual (regra, efeito, erro resultante) ou com código curto em uma única linha. Em Ordenar Elementos, cada elemento deve ser uma linha isolada.

Ao final de todos os processos e revisões, certifique-se de que o "total_questoes" corresponde ao número total de questões da prova com base no que já foi definido.