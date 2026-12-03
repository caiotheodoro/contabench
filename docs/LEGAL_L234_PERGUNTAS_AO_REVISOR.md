# Perguntas ao revisor tributário: achados L2, L3 e L4

Gerado por `scripts/legal_l234_review_evidence.py` (`make legal-l234-evidence`) a partir de
`data/manifests/legal_l234_review_evidence.json`; não editar à mão. Registro:
`DECISIONS.md D139`, `ISSUES.md` item 32.

Este documento não afirma o que a lei determina. As perguntas foram redigidas por um
engenheiro e ainda não foram lidas por um profissional. Os trechos citados são as linhas
das páginas do Planalto arquivadas no repositório, como lá estão; nenhum foi digitado.
As perguntas não fazem parte do pacote de revisão cega (`data/manifests/review_pack/`),
que não foi alterado, e nenhuma resposta está no repositório.

Como responder: marque uma alternativa por pergunta, indique o dispositivo (ato, artigo,
parágrafo, inciso) que sustenta a resposta e, se nenhuma alternativa servir, escreva a
sua. Uma resposta não altera o benchmark por si: a decisão é do responsável pelo projeto,
em registro datado.

## L2. IPI mantido para produto da Zona Franca de Manaus e Imposto Seletivo na mesma operação

### L2-1

A partir de 2027, em uma operação com produto de industrialização incentivada na Zona Franca de Manaus que mantenha alíquota positiva de IPI e que também esteja no campo de incidência do Imposto Seletivo, qual tributo é cobrado? Indique o dispositivo.

Texto arquivado:

- `ipi_not_cumulative_with_is` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > b) não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII, da Constituição Federal.
- `ipi_zero_except_zfm` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > a) terá suas alíquotas reduzidas a zero, exceto em relação aos produtos que tenham industrialização incentivada na Zona Franca de Manaus, conforme critérios estabelecidos em lei complementar; e
- `zfm_positive_ipi_rate` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > § 2º Aplicam-se as condições previstas no inciso II do caput e suas alíneas para os produtos industrializados na Zona Franca de Manaus que possuam alíquota positiva de IPI.

- ( ) (a) Somente o Imposto Seletivo.
- ( ) (b) Somente o IPI.
- ( ) (c) Os dois; a vedação de incidência cumulativa não alcança essa operação.
- ( ) (d) A hipótese não ocorre: nenhum produto reúne as duas condições.
- ( ) (e) Não é determinável com o texto vigente; depende de regulamentação.
- ( ) Outra resposta:

Dispositivo:

### L2-2

A expressão 'não incidirá de forma cumulativa' refere-se à mesma operação, ao mesmo produto ao longo da cadeia, ou a outra relação entre os dois impostos? Como se concilia com a regra de que o Imposto Seletivo pode ter o mesmo fato gerador e a mesma base de cálculo de outros tributos?

Texto arquivado:

- `ipi_not_cumulative_with_is` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > b) não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII, da Constituição Federal.
- `is_same_taxable_event_as_other_taxes` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > V - poderá ter o mesmo fato gerador e base de cálculo de outros tributos;

- ( ) (a) À mesma operação.
- ( ) (b) Ao mesmo produto ao longo da cadeia.
- ( ) (c) A outra relação (descreva).
- ( ) Outra resposta:

Dispositivo:

### L2-3

Para cada categoria de Imposto Seletivo do benchmark (bebidas açucaradas, bebidas alcoólicas, produtos fumígenos, veículos poluentes, bens minerais extraídos): um bem dessa categoria pode ter industrialização incentivada na Zona Franca de Manaus com alíquota positiva de IPI mantida a partir de 2027? Responda sim, não ou 'depende da classificação fiscal', com o dispositivo.

Texto arquivado:

- `zfm_regime_leaves_out` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > Art. 441. Não estão contemplados pelo regime favorecido da Zona Franca de Manaus:
- `ipi_zero_except_zfm` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > a) terá suas alíquotas reduzidas a zero, exceto em relação aos produtos que tenham industrialização incentivada na Zona Franca de Manaus, conforme critérios estabelecidos em lei complementar; e

- ( ) (a) Não, para todas as categorias.
- ( ) (b) Sim ou 'depende', para ao menos uma categoria.
- ( ) Outra resposta:

Dispositivo:

### L2-4

Se os dois impostos forem cobrados na mesma operação entre 2027 e 2032, enquanto o ICMS ainda é devido: o Imposto Seletivo integra a base de cálculo do IPI? Indique o dispositivo.

Texto arquivado:

- `ipi_not_cumulative_with_is` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > b) não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII, da Constituição Federal.

- ( ) (a) Sim.
- ( ) (b) Não.
- ( ) (c) A pergunta não se põe, porque os dois não são cobrados juntos.
- ( ) Outra resposta:

Dispositivo:

## L3. Exportação de bem mineral extraído e Imposto Seletivo

### L3-1

Na extração de bem mineral cujo produto é exportado pelo próprio extrativista, o Imposto Seletivo é devido? Indique o dispositivo e diga como lê o veto ao inciso I do art. 413 da LC 214/2025.

Texto arquivado:

- `is_not_on_exports` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > I - não incidirá sobre as exportações nem sobre as operações com energia elétrica e com telecomunicações;
- `is_on_extraction_whatever_destination` (`data/planalto_archive/corpus/ec132.htm.xz`)
  > VII - na extração, o imposto será cobrado independentemente da destinação, caso em que a alíquota máxima corresponderá a 1% (um por cento) do valor de mercado do produto.
- `lc214_export_non_incidence_vetoed` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > I - (VETADO);

- ( ) (a) Sim, é devido.
- ( ) (b) Não é devido.
- ( ) (c) Não é determinável com o texto vigente.
- ( ) Outra resposta:

Dispositivo:

### L3-2

Se devido: o imposto pertence à operação de venda que o item descreve (deve constar do total do documento e do valor a recolher dessa venda) ou a um evento anterior, a extração, fora da operação descrita? A resposta é a mesma para a venda no mercado interno do mesmo bem?

Texto arquivado:

- `taxable_event_is_the_extraction` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > V - da extração de bem mineral;
- `taxpayer_is_the_extractor` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > IV - o produtor-extrativista que realiza a extração; ou

- ( ) (a) Pertence à venda descrita, na exportação e no mercado interno.
- ( ) (b) Pertence à extração, evento anterior, nos dois casos.
- ( ) (c) A resposta difere entre exportação e mercado interno (explique).
- ( ) Outra resposta:

Dispositivo:

### L3-3

A base de cálculo na extração é o valor de referência, cuja metodologia cabe a ato do chefe do Poder Executivo da União. Esse ato foi publicado? Na sua falta, o valor da venda pode ser usado como base em um item de benchmark? A alíquota de 0,25% é a alíquota fixada em lei ordinária ou apenas o teto?

Texto arquivado:

- `base_is_a_reference_value` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > b) extração de bem mineral; ou
- `ceiling_for_extracted_minerals` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > § 2º As alíquotas do Imposto Seletivo respeitarão o percentual máximo de 0,25% (vinte e cinco centésimos por cento), nas operações com bens minerais extraídos. (Redação dada pela Lei Complementar nº 227, de 2026)

- ( ) (a) O valor da venda é aceitável como base.
- ( ) (b) O valor da venda não é aceitável; é preciso o valor de referência.
- ( ) Outra resposta:

Dispositivo:

### L3-4

A não incidência no fornecimento com fim específico de exportação a empresa comercial exportadora alcança o bem mineral extraído? Um item que diz apenas 'exportação direta' pode ser tratado da mesma forma?

Texto arquivado:

- `trading_company_supply` (`data/planalto_archive/corpus/lc214.htm.xz`)
  > Art. 426. O Imposto Seletivo não incide no fornecimento de bens com o fim específico de exportação a empresa comercial exportadora que atenda ao disposto no caput e nos §§ 1º e 2º do art. 82 desta Lei Complementar.

- ( ) (a) Alcança, e a exportação direta recebe o mesmo tratamento.
- ( ) (b) Não alcança, ou a exportação direta é tratada de outra forma.
- ( ) Outra resposta:

Dispositivo:

## L4. Crédito da etapa anterior negado em aquisição de uso ou consumo pessoal, até 2026

### L4-1

Nos itens de transição datados de 2025 e 2026, o enunciado declara como hipótese do benchmark que o crédito da etapa anterior é nulo em aquisição de uso ou consumo pessoal. Essa hipótese contraria norma vigente nesses anos para o ICMS, o PIS/Pasep, a COFINS ou o IPI? Indique o dispositivo.

Texto arquivado:

- `icms_no_credit_outside_the_activity` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > § 1º Não dão direito a crédito as entradas de mercadorias ou utilização de serviços resultantes de operações ou prestações isentas ou não tributadas, ou que se refiram a mercadorias ou serviços alheios à atividade do estabelecimento.
- `icms_use_or_consumption_from_2033` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > I – somente darão direito de crédito as mercadorias destinadas ao uso ou consumo do estabelecimento nele entradas a partir de 1º de janeiro de 2033; (Redação dada pela Lei Complementar nº 171, de 2019)
- `pis_credit_list_caput` (`data/planalto_archive/corpus/l10637.htm.xz`)
  > Art. 3o Do valor apurado na forma do art. 2o a pessoa jurídica poderá descontar créditos calculados em relação a: Produção de efeito (Vide Lei nº 11.727, de 2008) (Produção de efeitos) (Vide Medida Provisória nº 497, de 2010) (Regulamento) (Vide Lei Complementar nº 214, de 2025) Produção de efeitos
- `cofins_credit_list_caput` (`data/planalto_archive/corpus/l10833.htm.xz`)
  > Art. 3o Do valor apurado na forma do art. 2o a pessoa jurídica poderá descontar créditos calculados em relação a: (Produção de efeito) (Vide Medida Provisória nº 497, de 2010) (Regulamento) (Vide Lei Complementar nº 214, de 2025) Produção de efeitos

- ( ) (a) Não contraria.
- ( ) (b) Contraria, para ao menos um tributo.
- ( ) (c) Depende de qual tributo é o valor da etapa anterior.
- ( ) Outra resposta:

Dispositivo:

### L4-2

Se a hipótese está correta, qual dispositivo a sustenta para cada tributo (ICMS, PIS/Pasep, COFINS, IPI)? Uma 'aquisição de uso ou consumo pessoal' é sempre 'alheia à atividade do estabelecimento'?

Texto arquivado:

- `icms_credit_right` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > Art. 20. Para a compensação a que se refere o artigo anterior, é assegurado ao sujeito passivo o direito de creditar-se do imposto anteriormente cobrado em operações de que tenha resultado a entrada de mercadoria, real ou simbólica, no estabelecimento, inclusive a destinada ao seu uso ou consumo ou ao ativo permanente, ou o recebimento de serviços de transporte interestadual e intermunicipal ou de comunicação.
- `icms_no_credit_outside_the_activity` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > § 1º Não dão direito a crédito as entradas de mercadorias ou utilização de serviços resultantes de operações ou prestações isentas ou não tributadas, ou que se refiram a mercadorias ou serviços alheios à atividade do estabelecimento.
- `icms_presumed_outside_the_activity` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > § 2º Salvo prova em contrário, presumem-se alheios à atividade do estabelecimento os veículos de transporte pessoal.
- `icms_use_or_consumption_from_2033` (`data/planalto_archive/corpus/lc87.htm.xz`)
  > I – somente darão direito de crédito as mercadorias destinadas ao uso ou consumo do estabelecimento nele entradas a partir de 1º de janeiro de 2033; (Redação dada pela Lei Complementar nº 171, de 2019)
- `pis_credit_inputs` (`data/planalto_archive/corpus/l10637.htm.xz`)
  > II - bens e serviços, utilizados como insumo na prestação de serviços e na produção ou fabricação de bens ou produtos destinados à venda, inclusive combustíveis e lubrificantes, exceto em relação ao pagamento de que trata o art. 2o da Lei no 10.485, de 3 de julho de 2002, devido pelo fabricante ou importador, ao concessionário, pela intermediação ou entrega dos veículos classificados nas posições 87.03 e 87.04 da TIPI; (Redação dada pela Lei nº 10.865, de 2004)
- `cofins_credit_inputs` (`data/planalto_archive/corpus/l10833.htm.xz`)
  > II - bens e serviços, utilizados como insumo na prestação de serviços e na produção ou fabricação de bens ou produtos destinados à venda, inclusive combustíveis e lubrificantes, exceto em relação ao pagamento de que trata o art. 2o da Lei no 10.485, de 3 de julho de 2002, devido pelo fabricante ou importador, ao concessionário, pela intermediação ou entrega dos veículos classificados nas posições 87.03 e 87.04 da Tipi; (Redação dada pela Lei nº 10.865, de 2004)
- `pis_no_credit_caput` (`data/planalto_archive/corpus/l10637.htm.xz`)
  > § 2o Não dará direito a crédito o valor: (Redação dada pela Lei nº 10.865, de 2004)
- `cofins_no_credit_caput` (`data/planalto_archive/corpus/l10833.htm.xz`)
  > § 2o Não dará direito a crédito o valor: (Redação dada pela Lei nº 10.865, de 2004)

- ( ) (a) Há dispositivo para cada tributo que o item pode conter.
- ( ) (b) Não há dispositivo que se possa citar para ao menos um tributo.
- ( ) Outra resposta:

Dispositivo:

### L4-3

Nos itens de serviço, em que o tributo legado é o ISS, há algum crédito a negar? O enunciado deveria dizer a que tributo se refere o valor da etapa anterior (`prior_stage_tax_paid_brl`)?

- ( ) (a) Não há crédito de ISS; o enunciado deveria nomear o tributo.
- ( ) (b) O enunciado é suficiente como está.
- ( ) Outra resposta:

Dispositivo:

### L4-4

Para cada item da folha de respostas cujo gabarito muda com o indicador: o valor do gabarito está certo, o valor sem o indicador está certo, ou o item não é determinável?

- ( ) (a) O gabarito está certo em todos.
- ( ) (b) O valor sem o indicador está certo em ao menos um.
- ( ) (c) Ao menos um item não é determinável.
- ( ) Outra resposta:

Dispositivo:

## Folha de respostas da pergunta L4-4

Itens de `dev` e `val_cal` cujo gabarito muda com o indicador `is_personal_consumption`. Os itens de `test_frozen` não foram gerados e não são conhecidos.

| Item | Data | Regime | Tipo | Tributo da etapa anterior | Crédito no gabarito | Crédito sem o indicador | Tributo principal no gabarito | Tributo principal sem o indicador | Certo: gabarito / sem o indicador / indeterminável |
|---|---|---|---|---|---|---|---|---|---|
| `dev_T6_0024` | 2026-06-15 | `lucro_real` | `goods` | 32.40 | 0.00 | 32.40 | 192.30 | 159.90 |  |
| `dev_T6_0042` | 2026-06-15 | `lucro_real` | `goods` | 360.00 | 0.00 | 360.00 | 2136.77 | 1776.77 |  |
| `val_cal_T6_0006` | 2026-06-15 | `lucro_real` | `goods` | 39.20 | 0.00 | 39.20 | 232.66 | 193.46 |  |
| `val_cal_T6_0012` | 2026-06-15 | `lucro_real` | `goods` | 308.00 | 0.00 | 308.00 | 1323.68 | 1015.68 |  |
| `val_cal_T6_0060` | 2026-06-15 | `lucro_real` | `goods` | 32800.00 | 0.00 | 32800.00 | 140964.18 | 108164.18 |  |
