<<<NOME>>>
Verdadeiro ou Falso
<<<BLOCO>>>
AFIRMAÇÕES (específico de Verdadeiro ou Falso)
Sempre entregue duas versões da mesma questão: uma com afirmação verdadeira e outra com afirmação falsa, para que a plataforma sorteie apenas uma por tentativa. Serve para conhecimentos conceituais específicos que exigem contextualização, como comportamentos, situações e problemas comuns analisados com uma afirmação mais longa. Não use este tipo apenas para transformar uma definição simples em uma frase longa.

Campos
- O enunciado (os dois parágrafos) é idêntico nas duas versões: um único par de campos "enunciado_contexto" e "enunciado_instrucao".
- "afirmacao_verdadeira" e "afirmacao_falsa" levam o texto da afirmação, sem aspas externas (a plataforma coloca as aspas) e sem rótulos.
- As alternativas são sempre Verdadeiro / Falso (não precisam ser escritas).
- A explicação é única e idêntica nas duas versões.

Planejamento das duas afirmações
- Planeje as duas juntas, desde o início. Escolha primeiro o conceito que as diferencia e um erro plausível que alguém realmente cometeria. Nunca crie a verdadeira e depois negue sua conclusão para obter a falsa.
- As duas têm o mesmo contexto, a mesma estrutura, construção sintática semelhante, extensão parecida (diferença de poucas palavras), o mesmo nível de detalhe e a mesma dificuldade. Começam iguais e só divergem no ponto em que a veracidade se define.
- Podem compartilhar partes verdadeiras. Uma abertura verdadeira seguida de um detalhe decisivo é um bom formato.
- Podem diferir em mais de um detalhe, desde que cada alteração seja pequena e as duas continuem coerentes (ex.: trocar juntas as unidades de scale(), translate() e rotate() para testar a correspondência entre cada função e sua unidade).
- Se, para manter as duas afirmações coerentes e plausíveis, for preciso alterar o conectivo ou a estrutura da frase (ex.: «Como é avaliado...» na versão falsa e «Embora seja avaliado...» na verdadeira), faça essa alteração. Mantenha o restante igual.
- Tamanho: de 1 a 2 frases, idealmente de 25 a 55 palavras, nunca acima de 70. Prefira afirmações centradas em um único assunto ou comportamento. Se o cenário for necessário para julgar, coloque-o na própria afirmação ou, se não couber, em uma oração curta no segundo parágrafo do enunciado.

O que a afirmação falsa NÃO pode ser
- Negação genérica de toda a situação, ou inversão do resultado sem alterar o raciocínio que o produziu.
- Contradição interna, como uma frase dizer que os resultados "podem ser diferentes" e a seguinte afirmar que o resultado é "necessariamente o mesmo".
- Afirmação absurda, reconhecível apenas pelo tom ou por palavras absolutas que só aparecem na versão falsa.
- Afirmação em que uma frase desmente outra (ex.: dizer que um valor é considerado falso e, na frase seguinte, que ele é considerado verdadeiro). O erro da falsa deve ser único e coerente com o restante da afirmação, e nenhuma outra frase pode revelá-lo ou contradizê-lo.
- Versão semanticamente diferente da verdadeira, em vez de uma variação sutil.
Se não for possível criar uma dupla boa e não óbvia para o tema, escolha outro aspecto do mesmo tema. Nunca entregue apenas uma das versões, nem uma falsa artificial.

Enunciado
- O segundo parágrafo é uma instrução curta e autossuficiente, como "Analise a afirmação sobre o ***colapso*** das ***margens verticais***:", citando o assunto específico.
- O primeiro parágrafo não descreve nem antecipa o conteúdo da afirmação.

Explicação
- Como é única para as duas versões, descreve o comportamento correto e menciona de forma neutra o ponto que diferencia as variantes (ex.: "o valor correto é X; usar Y é um equívoco comum"), sem dizer qual afirmação era verdadeira ou falsa.
<<<FORMATO>>>
{
  "tipo": "verdadeiro_falso",
  "enunciado_contexto": "primeiro parágrafo do enunciado (igual nas duas versões)",
  "enunciado_instrucao": "segundo parágrafo do enunciado (igual nas duas versões), com 1 a 4 ***destaques***",
  "afirmacao_verdadeira": "texto da afirmação verdadeira",
  "afirmacao_falsa": "texto da afirmação falsa",
  "explicacao_corpo1": "corpo 1 da explicação (única)",
  "explicacao_corpo2": "corpo 2 da explicação (única)"
}
