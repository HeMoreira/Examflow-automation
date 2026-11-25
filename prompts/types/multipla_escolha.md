<<<NOME>>>
Múltipla Escolha
<<<BLOCO>>>
ALTERNATIVAS (específico de Múltipla Escolha)
Quatro alternativas, exatamente uma correta. A correta vai no campo "alternativa_correta" e as três incorretas no campo "alternativas_incorretas" (a plataforma embaralha depois). Serve para revisar um conceito ou comparação importante, forçando o aluno a distinguir afirmações muito próximas.

Procedimento obrigatório antes de escrever
1. Escreva a alternativa correta. Defina P1 e P2 (na ordem de leitura), cada um com versão correta e incorreta.
2. O trecho comum deve ser idêntico, palavra por palavra, nas quatro alternativas. Nenhuma incorreta pode diferir da correta em um terceiro ponto (ex.: trocar verbo, comando ou termo fora de P1 e P2). Se precisar de um terceiro ponto, redesenhe a questão.
3. Monte as incorretas nesta ORDEM FIXA no campo alternativas_incorretas:
 1ª: P1 correto + P2 incorreto
 2ª: P1 incorreto + P2 correto
 3ª: P1 incorreto + P2 incorreto
4. Confira que as quatro alternativas são distintas entre si e que cada combinação aparece uma única vez.
Se o revisor apontar problema de ordem ou de estrutura, reconstrua a questão por este procedimento, sem remendar apenas uma alternativa.

Sintaxe: dois pontos de divergência
- As quatro alternativas têm a mesma estrutura e as mesmas frases, diferindo apenas em dois pontos independentes. Cada ponto tem uma versão correta e uma incorreta, formando as quatro combinações: (1) correto + correto, que é a resposta; (2) correto + incorreto; (3) incorreto + correto; (4) incorreto + incorreto.
- Os pontos de divergência devem ser curtos (poucas palavras): troque palavras-chave confundíveis entre si ou adicione/remova um conceito-chave que altere a veracidade (ex.: "só deve existir um <main> visível por documento" vira "só deve existir um <main> por documento"). Mudanças maiores de conceito só em último caso, pois favorecem a memorização da sintaxe.
- Tamanho: se o primeiro ponto incorreto for menor que sua versão correta, o segundo ponto incorreto deve ser maior ou igual à sua versão correta, e vice-versa. Isso evita que a correta seja sempre a maior ou a menor.
- Leitura dinâmica: a ordem das informações deve ser trecho comum, primeiro ponto, segundo ponto, fim. O primeiro ponto aparece quando o aluno já tem informação para avaliá-lo e elimina duas alternativas; o segundo decide entre as duas restantes; nenhuma leitura exige voltar atrás. Nunca apresente um ponto antes de o aluno ter o contexto para julgá-lo. Se um termo de sintaxe só pode ser avaliado depois de ler o efeito descrito, mantenha-o idêntico nas quatro alternativas e varie o efeito, ou apresente o efeito antes dele.
- Ao trocar termos entre alternativas, troque-os em todos os lugares em que aparecem, para que nenhuma alternativa se destaque por repetir ou não repetir termos. Exemplo: em uma questão sobre as camadas do box model, trocar apenas um nome por outro faz a correta ser a única com quatro nomes distintos; o ideal é permutar os nomes entre as funções (padding no lugar de margin e vice-versa, ao invés de manter "margin" e "margin" na mesma alternativa).
- Bom exemplo: "Comentários são delimitados por /* e */, podendo ocupar várias linhas e servindo para documentar trechos sem executar as declarações comentadas." As variações trocam apenas os delimitadores (/* */ por <!-- -->) e o efeito (sem executar por executando normalmente). O primeiro ponto elimina duas opções e o segundo decide entre as restantes.
<<<FORMATO>>>
{
  "tipo": "multipla_escolha",
  "enunciado_contexto": "primeiro parágrafo do enunciado",
  "enunciado_instrucao": "segundo parágrafo do enunciado, com 1 a 4 ***destaques***",
  "alternativa_correta": "texto da alternativa correta",
  "alternativas_incorretas": ["incorreta 1", "incorreta 2", "incorreta 3"],
  "explicacao_corpo1": "corpo 1 da explicação",
  "explicacao_corpo2": "corpo 2 da explicação"
}
