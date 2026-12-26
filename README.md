# EPG BR personalizado

Guia XMLTV de horários e títulos de programas para canais brasileiros. Não contém transmissões, credenciais, URLs de playlists, dados de conta ou links de acesso a canais.

## URL no player
- XMLTV compactado: https://raw.githubusercontent.com/victorn198/epg-br-custom/main/guide.xml.gz
- XMLTV normal: https://raw.githubusercontent.com/victorn198/epg-br-custom/main/guide.xml
- Cobertura e fontes: [coverage.json](coverage.json)

## Metodologia
O gerador cruza nomes exatos, variantes de qualidade e aliases explícitos, sem correspondência aproximada entre emissoras diferentes ou afiliadas ambíguas. Mantém os nomes editados e o prefixo original como variantes de cada canal. Usa as grades públicas de EPG Brasil (vinnyoliveira/epg-br), BrazilTVEPG (limaalef/BrazilTVEPG) e EPG.pw, dá preferência às fontes com programas atuais e mantém horários de Brasília. Preserva o histórico disponível de até sete dias com atualizações posteriores. Não inventa horários, não inclui descrições ou imagens copiadas e não preenche lacunas com programação fictícia. Horários estão sujeitos a alterações das emissoras; histórico do EPG não significa que existe gravação/catch-up.

O arquivo coverage.json diferencia canais com programação atual, canais sem programação atual e canais sem grade confirmada. Nomes duplicados compartilham a mesma entrada. A associação final no reprodutor depende dos IDs e do algoritmo do aplicativo; estes dados não garantem associação automática.

## Atualização
Execute `python refresh.py && python validate.py`. A rotina agendada do GitHub Actions executa a cada seis horas. Em falha, mantém o último XML válido. A programação disponível depende das fontes.
