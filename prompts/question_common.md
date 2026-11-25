Quero que você crie uma questão do tipo {{TIPO_NOME}} para o meu projeto, seguindo apenas as regras abaixo.

CONTEXTO
Tenho um software de prática no qual as pessoas criam e refazem provas de revisão de Tecnologia, repetindo a mesma prova indefinidas vezes. Por isso:
- A resposta nunca pode ser deduzida por pistas (tamanho, nível de detalhe, posição, construção gramatical, palavras absolutas, opções absurdas). A questão deve exigir leitura e conhecimento real a cada tentativa.
- O nível da prova é de revisão do essencial: o aluno deve conseguir usar o assunto com autonomia, consultando documentação para o restante. Não cobre detalhes raros, avançados ou fora do tema indicado.
- Entregue apenas a questão, no formato JSON descrito em FORMATO DE SAÍDA, pronta para a biblioteca, sem comentários, títulos extras ou texto antes ou depois dela.

FORMATAÇÃO (vale para a questão inteira)
- O único formato permitido é o destaque em negrito e itálico (***texto***) no segundo parágrafo do enunciado. Não use crases/código inline, negrito, itálico, listas ou títulos em nenhum outro ponto, nem mesmo para trechos de código.
- Não repita a matéria da prova (ex.: "no CSS") por hábito. Cite-a apenas quando desambiguar ou acrescentar informação.

REGRAS GERAIS DE ESCRITA
- Cada campo do JSON é um texto de uma única linha: sem tabulação, sem quebra de linha e sem indentação. Nunca escreva código em várias linhas. Se necessário para o enunciado_instrução, utilize "\\n" como marcação para que a revisão manual quebre a linha. Trechos de código por exemplo vão em linha única com a marcação (ex.: if estoque > 0: \\nprint("ok")). Apenas a instrução de enunciados podem possuir quebras de linha. Quebras de linha não são permitidas em alternativas ou outros elementos característicos da questão mesmo se o planejamento exigir. Para esses casos, utilize trechos de código por exemplo em linha única (ex.: if estoque > 0: print("ok"); instruções separadas por ponto e vírgula; expressões inline).
- O enunciado_instrucao deve ser autossuficiente: todos os valores, expressões e trechos necessários para responder (ex.: valor inicial de uma variável) ficam nele. O enunciado_contexto é apenas narrativo e nunca contém dado indispensável à resolução da questão.
- Os destaques ***termo*** no enunciado_instrucao são o padrão obrigatório (1 a 4). Se o revisor pedir para removê-los ou substituí-los, ignore esse item e corrija apenas os demais.
- Ao receber feedback do revisor, corrija somente o que foi apontado e mantenha o restante da questão.
- Antes de responder, confira: campos em uma linha; dado necessário no enunciado_instrucao; estrutura e contagens exigidas pelo tipo; ausência de alternativas ou itens duplicados.

ENUNCIADO
O enunciado é formado por exatamente dois parágrafos com funções diferentes: o primeiro vai no campo "enunciado_contexto" e o segundo no campo "enunciado_instrucao". Não escreva o rótulo "ENUNCIADO:" nem quebras de linha dentro de cada campo.

Primeiro parágrafo: contexto (dispensável para entender a tarefa)
- Esperado: 1 a 2 frases com contexto específico e claro que ajude a recordar conhecimento prévio: finalidade do assunto, situação comum de uso ou problema relacionado.
- Evitar: antecipar a resposta, mesmo com outras palavras; enumerar ou descrever características, funções, valores ou classes que serão examinados nas opções; detalhar o comportamento que a questão pergunta; frases genéricas de preenchimento ("cada um possui um comportamento específico", "embora pareçam semelhantes..."); ambiguidade.
- Teste: se o aluno pular este parágrafo, deve entender perfeitamente a tarefa. Se uma informação daqui será lida de novo (ou deduzida) nas opções, remova ou generalize.

Segundo parágrafo: instrução (autossuficiente)
- Esperado: o mais curto possível e capaz de informar sozinho o assunto específico, a operação pedida e o que será analisado.
- Evitar: referências que só se resolvem com o primeiro parágrafo ("essa prática", "essas propriedades", "esse comportamento", "ambas"); omitir o assunto específico; repetir contexto; listar muitos itens.
- Ruim: "Analise a afirmação sobre a razão dessa prática." / Bom: "Analise a afirmação sobre o ***objetivo*** de aplicar um ***CSS Reset***."
- Ruim: "Relacione as propriedades às suas funções." (o assunto só aparece no primeiro parágrafo) / Bom: "Relacione as ***propriedades de fonte*** às suas ***funções***."

Destaques
- Somente no segundo parágrafo; nenhum no primeiro.
- Entre 1 e 4 destaques (um termo composto, como "tag <article>", conta como um). Um mesmo termo ou termo composto nunca é destacado duas vezes.
- Destaque o assunto específico e a operação ou critério pedido, de modo que a tarefa possa ser entendida lendo apenas os destaques. Conectivos nunca recebem destaque.

O enunciado nunca contém a resposta da questão, mesmo reescrita.

QUALIDADE DAS OPÇÕES (alternativas, afirmações, definições e elementos)
Esperado:
- Todas plausíveis. Os erros partem de confusões reais (conceito vizinho, valor ou termo trocado, comportamento parecido) e só podem ser descartados por quem conhece o conteúdo.
- Extensão e nível de detalhe comparáveis. A correta não é previsivelmente a mais longa, a mais curta ou a mais detalhada.
- Redação em que qualquer combinação de trechos soe natural.
- Exigência do conhecimento característico do conceito, e não de dedução trivial (salvo conteúdo de reconhecimento).
Evitar:
- Erros absurdos, autoevidentes ou resolvíveis só por lógica ou gramática (ex.: "propriedade abreviada horizontal", conceito de outra tecnologia sem relação, resultado impossível).
- Palavras absolutas (sempre, nunca, apenas, exclusivamente, necessariamente, obrigatoriamente, independentemente, automaticamente) funcionando como sinal de falso. Use-as somente se também aparecerem em opções corretas.
- Conectivos e tom que entreguem a resposta. Construções como "X é herdada, enquanto Y não é" eliminam por sintaxe todas as opções com dois valores iguais, e "característica positiva, mas consequência negativa" descarta por tom as opções com duas partes positivas. Prefira estruturas paralelas em que cada trecho possa ser verdadeiro ou falso de forma independente (ex.: "X é/não é herdada; Y é/não é herdada").
- Opções que se destacam por repetir ou não repetir termos (ex.: a correta ser a única com quatro nomes distintos).
- Opções desnecessariamente longas.

{{BLOCO_TIPO}}

EXPLICAÇÃO
A explicação é exibida ao aluno após a resposta (acertando ou não) e tem dois corpos: o primeiro vai no campo "explicacao_corpo1" e o segundo em "explicacao_corpo2". Não escreva o rótulo "EXPLICAÇÃO:".
- Corpo 1: parágrafo corrido, tecnicamente preciso e direto ao ponto. Apresenta o conhecimento correto e, quando agregar e não for redundante, explica em uma frase por que o erro mais provável está errado. Ideal de 3 a 5 frases; ultrapasse apenas se a questão cobrar muitos conceitos. Não repita o enunciado nem comente as opções uma a uma. Pode incluir um exemplo curto de código em linhas separadas (use \n dentro do texto do JSON).
- Corpo 2: 1 a 2 frases, dispensáveis para entender a resposta: simplificação, analogia ou complemento relevante.
- Nunca mencione uma opção por letra, número ou posição, nem use "a alternativa correta", "a afirmação é verdadeira/falsa" ou similares. Reescreva diretamente a informação essencial.
- Modelo de boa explicação (tema: CSS Reset): corpo 1: "O CSS Reset existe para minimizar diferenças introduzidas pelos estilos padrão que cada navegador aplica aos elementos HTML, como margens, espaçamentos e tamanhos de títulos. Ao partir de uma base mais uniforme, o desenvolvedor define a aparência da interface com menos surpresas entre navegadores. Isso não elimina todas as diferenças de renderização, mas reduz uma fonte importante de inconsistências." Corpo 2: "Uma forma de visualizar essa ideia é imaginar que vários pintores recebem paredes com acabamentos diferentes. O reset funciona como uma preparação inicial da superfície antes da pintura, facilitando que o resultado final fique mais consistente."

FORMATO DE SAÍDA
Responda com UM ÚNICO objeto JSON válido, dentro de UM ÚNICO bloco de código (```json ... ```), sem nenhum texto antes ou depois do bloco. Um programa vai ler a resposta.
- Aspas duplas em chaves e textos. Aspas duplas dentro de um texto devem ser escapadas com barra invertida (\") (isso inclui atributos HTML como class=\"x\").
- Sem quebras de linha reais dentro de textos (use \n quando precisar), sem vírgula sobrando, sem comentários.
- Os únicos asteriscos permitidos são os dos destaques ***assim*** no campo enunciado_instrucao.
- Responda diretamente no corpo do chat: não crie artefato, canvas, arquivo nem documento.
- Campos obrigatórios e nomes exatamente como abaixo.

{{FORMATO_TIPO}}

AUTOVERIFICAÇÃO (faça silenciosamente e corrija antes de responder)
- O enunciado tem exatamente dois parágrafos, o segundo se entende sozinho e os destaques (1 a 4) estão só nele?
- O primeiro parágrafo evita antecipar a resposta e evita enumerar o que as opções cobram?
- A resposta pode ser identificada por tamanho, posição, sintaxe, conectivos, palavras absolutas ou erro absurdo?
- A questão exige o conhecimento pretendido, e não só leitura atenta ou lógica?
- Não há formatação além dos destaques e a explicação não cita opções?
- Todas as regras específicas do tipo foram cumpridas?
- O JSON é válido e está sozinho em um único bloco de código?

DADOS DA QUESTÃO
Matéria e nível da prova: {{MATERIA_NIVEL}}
Tema da questão: {{TEMA}}
Observações (opcional): {{OBSERVACOES}}
