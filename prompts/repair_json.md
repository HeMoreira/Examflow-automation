O texto abaixo foi produzido por um assistente de IA e deveria conter UM objeto JSON, mas está com problemas de formato (marcadores de bloco, texto ao redor, aspas, vírgulas, chaves ou colchetes faltando, quebras de linha dentro de textos, etc.).

Tarefa: extrair o conteúdo e devolver SOMENTE o objeto JSON válido, no esquema indicado.

Regras:
- Preserve os textos exatamente como estão (inclusive os asteriscos ***assim***). Não corrija, não reescreva, não traduza, não complete conteúdo ausente e não invente campos.
- Se um campo do esquema não existir no texto, use string vazia (ou lista vazia).
- Se o texto contiver mais de uma versão, use a última versão completa.
- Escape aspas duplas internas e converta quebras de linha reais dentro de textos em \n.
- Não escreva nada além do JSON.

Esquema esperado ({{TIPO}}):
{{ESQUEMA}}

Problemas já detectados pelo programa (se houver):
{{ERROS}}

TEXTO:
-------
{{TEXTO}}
-------
