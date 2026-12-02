# Instruções ao revisor

O(a) senhor(a) recebeu três arquivos: estas instruções, `caderno.md` (os itens) e `respostas.json` (onde responder). O objetivo é saber se o gabarito de um conjunto de questões tributárias sintéticas está certo. O gabarito não está em nenhum desses arquivos, e é assim de propósito: precisamos da sua resposta, obtida sem vê-lo.

O pacote traz ainda `kit_manifest.json` e `SHA256SUMS`. Servem só para conferir que os arquivos chegaram íntegros (`sha256sum -c SHA256SUMS`); não é preciso abri-los. Ao terminar, devolva apenas `respostas.json`, com esse nome.

## O que pedimos

1. Responda cada item do caderno na ordem em que aparece, com o seu próprio conhecimento e as fontes que usaria no seu trabalho (legislação, tabelas oficiais, soluções de consulta).
2. Trabalhe sozinho(a). Não converse sobre os itens com o outro revisor nem com a equipe do projeto antes de entregar. Dúvidas sobre o formato do arquivo podem ser feitas a qualquer momento; dúvidas sobre o conteúdo de um item devem ser escritas no próprio item (ver "Objeções").
3. Não abra o repositório do projeto nem execute o seu código: ele calcula o gabarito.
4. Não use assistentes de inteligência artificial para responder.
5. Não há resposta esperada. Um item em que o(a) senhor(a) discorda do gabarito é tão útil quanto um em que concorda. Se não for possível responder, diga isso; não estime.

## O que é um item

Cada item reproduz, palavra por palavra, o enunciado que um modelo de linguagem recebe: uma linha de contexto com a data de referência, uma frase sobre a operação, o bloco `DADOS` com todos os dados do caso e o bloco `ALVO`, que define o valor pedido em `primary_tax_brl` e os demais campos. Todas as empresas e CNPJs são fictícios.

- A resposta é a que vale **na data de referência do item**, que pode ser futura (até 2033). Para datas futuras, aplique a legislação já publicada para aquela data.
- O bloco `ALVO` contém hipóteses declaradas ("hipótese deste benchmark"). Responda **seguindo as hipóteses declaradas**, mesmo que discorde delas, e registre a discordância como objeção do tipo `convention_contradicts_law`. Assim separamos um erro de cálculo de uma premissa discutível.
- As alíquotas de referência de CBS e IBS são dados do item, não lei; use as que o item informa.
- Itens parecidos podem aparecer com datas diferentes. Responda cada um de forma independente.

## Como preencher `respostas.json`

O arquivo é texto no formato JSON. Abra-o em um editor de texto simples (não em planilha: planilhas apagam zeros à esquerda de códigos). Altere apenas os valores; não apague nem renomeie chaves, não acrescente itens. Não mude a ordem dos itens: ela identifica o seu caderno. Salve como UTF-8 sem BOM.

No início, em `reviewer`:

- `reviewer_kind`: `"professional"`.
- `credential_kind`: `"CRC"`, `"OAB"` ou `"other"`. Não escreva seu nome nem o número de registro; a identificação fica com o responsável pelo projeto, fora do repositório.
- `pseudonym`: um apelido de sua escolha, sem dados pessoais.
- `attests_blind_and_independent`: `true` se seguiu os itens 2 a 4 acima; `false` caso contrário (explique em `notes_pt` do primeiro item).
- `date_completed`: data da entrega, `AAAA-MM-DD`.

Em cada item:

- `status`:
  - `"answered"`: respondeu ao menos um campo.
  - `"cannot_determine"`: examinou o item e concluiu que ele não pode ser respondido como está. Exige uma objeção.
  - `"not_reviewed"`: não examinou o item (valor inicial).
- `answers`: um valor por campo pedido. Deixe `null` no campo que não conseguir determinar. Formatos:
  - valores em reais: texto com ponto decimal e exatamente duas casas, sem separador de milhar nem "R$": `"1234.56"`, `"0.00"`. Diferenças de até cinco centavos em relação ao gabarito são desprezadas;
  - códigos: texto, só com os dígitos ou com o marcador indicado no caderno: `"5102"`, `"04"`, `"NA_PRE_2026"`;
  - sim/não: `true` ou `false`, sem aspas;
  - faixa: número inteiro de 1 a 6, sem aspas;
  - lista de defeitos: `[]` se não houver, ou por exemplo `["WRONG_SITUS_LC116_ART3"]`.
- `objection`: `null`, ou um objeto `{"kind": "...", "text_pt": "..."}` com `kind` igual a:
  - `"prompt_ambiguous"`: o enunciado admite mais de uma resposta;
  - `"facts_inconsistent"`: os dados se contradizem ou descrevem uma situação impossível;
  - `"convention_contradicts_law"`: uma hipótese declarada no enunciado contraria a lei;
  - `"other"`.
  Uma objeção pode acompanhar uma resposta.
- `legal_basis_pt` (opcional, recomendado): os dispositivos em que se apoiou.
- `notes_pt` (opcional): qualquer observação.

Nos itens de transição (os que definem `net_price_ex_tax_brl`), além do valor líquido a recolher, pedimos o valor de cada tributo que compõe a operação: ICMS ou ISS, PIS/COFINS, IPI, CBS, IBS e Imposto Seletivo. Cada um é o valor devido **antes** da compensação de 2026 e de qualquer crédito; escreva `"0.00"` para o tributo que não é devido naquela data.

## Perguntas sobre premissas

Em `conventions` há perguntas sobre premissas que o gabarito adota e que nenhuma fonte do projeto resolve. Responda em `answer` com `"concordo"`, `"discordo"` ou `"sem_opiniao"`, e escreva o fundamento em `basis_pt` (obrigatório se discordar).

- `CONV_CBS_IBS_OUT_OF_ICMS_ISS_BASE`: nos itens de transição datados de 2026 a 2032, o gabarito calcula o ICMS e o ISS (por dentro) sem incluir a CBS nem o IBS na base de cálculo desses tributos. O(a) senhor(a) concorda que, nesses anos, a CBS e o IBS não integram a base de cálculo do ICMS nem a do ISS?
- `CONV_IBS_RATE_2029_2032`: nos itens datados de 2029 a 2032, o enunciado manda aplicar ao IBS a alíquota de referência de 2033 multiplicada por um fator dado nos dados (`ibs_fator_transicao`) e cobrar a CBS pela alíquota de referência integral, e declara isso como hipótese. O(a) senhor(a) conhece norma vigente que fixe outra regra para esses anos? Responda `"concordo"` se a hipótese não contraria norma vigente.

## O que acontece depois

1. O arquivo é conferido por um programa que só verifica o formato. Se houver erro de formato, o arquivo volta ao(à) senhor(a) com a lista dos erros; nada é corrigido por nós.
2. Depois que os dois revisores entregam, as respostas são comparadas entre si e com o gabarito. A partir daí as respostas entregues não mudam.
3. Todo item em que alguma resposta difere do gabarito, em que os revisores diferem entre si, que ficou sem resposta ou que recebeu objeção vai a uma reunião de resolução, na qual os revisores veem o gabarito e a resposta um do outro e decidem, com o fundamento legal, se o gabarito está certo, se está errado ou se o item é defeituoso.
4. O resultado é publicado com o número de itens, o número de erros e um limite superior para a taxa de erro, inclusive se for desfavorável ao projeto.

Tempo: registre, se puder, o tempo total gasto em `notes_pt` do último item. Não há limite de tempo por item.
