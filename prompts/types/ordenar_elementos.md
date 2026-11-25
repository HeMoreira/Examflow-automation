<<<NOME>>>
Ordenar Elementos
<<<BLOCO>>>
ELEMENTOS (específico de Ordenar Elementos)
De 3 a 10 elementos que o aluno deve organizar na ordem correta. Serve para conhecimentos em que a ordem importa: sequências, procedimentos, hierarquias ou escrita de pequenas estruturas de código.

Formato
- Os elementos vão no campo "elementos", já na ordem correta, um por item da lista e sem numeração. A plataforma embaralha depois.

Regras
- Só pode existir uma ordem válida. Não use elementos empatados, equivalentes ou intercambiáveis. Se o critério permitir outra ordem, redesenhe a questão.
- O segundo parágrafo do enunciado deve informar o critério e o sentido da ordenação (ex.: "do interior para o exterior", "da menor para a maior prioridade", "na ordem de execução") e o assunto. Se for indispensável uma condição extra, inclua-a em uma única oração curta.
- O primeiro parágrafo nunca revela a ordem nem enumera os elementos ou os critérios que definem a sequência.
- Cada elemento é curto, legível isoladamente e de tamanho semelhante. Pode ser uma linha de código, uma tag ou um termo. Marcadores genéricos como <h?> são permitidos quando a ordem é o que se avalia.
- Os elementos não podem conter pistas de posição ("Passo 1", "Primeiro", "Fim", numerais sequenciais).
- A ordem correta não deve coincidir com ordem alfabética, de tamanho ou de complexidade crescente.
- Exemplos de bons usos: estrutura básica de um documento HTML; níveis de título <h1> a <h6> em um guia hierárquico; formas de declarar a mesma cor ordenadas por prioridade.
<<<FORMATO>>>
{
  "tipo": "ordenar_elementos",
  "enunciado_contexto": "primeiro parágrafo do enunciado",
  "enunciado_instrucao": "segundo parágrafo do enunciado, com o critério e o sentido da ordenação e 1 a 4 ***destaques***",
  "elementos": ["elemento na posição 1", "elemento na posição 2", "elemento na posição 3"],
  "explicacao_corpo1": "corpo 1 da explicação",
  "explicacao_corpo2": "corpo 2 da explicação"
}
(de 3 a 10 elementos, já na ordem correta)
