# Credenciais digitais BRAZ-TESOL (Open Badges 2.0)

Sistema de emissão de Open Badges com custo zero, hospedado no GitHub Pages.
Cada evento tem seu próprio badge, com **sua própria arte** — basta fazer upload
do PNG na pasta do evento.

## Configuração inicial (uma única vez)

1. Crie um repositório público no GitHub (ex.: `braztesol-badges`) e envie estes arquivos.
2. Em **Settings → Pages**, ative o GitHub Pages a partir da branch `main`, pasta raiz (`/`).
3. Edite `config.json`:
   - `base_url`: a URL do Pages (ex.: `https://braztesol.github.io/braztesol-badges`)
     ou o domínio próprio, se configurar um CNAME (ex.: `https://badges.braztesol.org.br`).
   - `salt`: substitua por uma string aleatória longa (30+ caracteres) e **nunca mais mude**
     — o salt é publicado nas assertions (exigência do padrão) e trocar depois quebra a
     correspondência de e-mails já emitidos.
   - `accent_color`: cor de destaque das páginas de claim (pode usar a cor institucional).
4. Gere o perfil do emissor: `python scripts/issue.py issuer`
5. Commit e push.

> ⚠️ O repositório **precisa ser público**: é isso que torna as credenciais verificáveis
> no modelo "hosted" do Open Badges 2.0. Nenhum e-mail aparece em texto puro — as
> assertions publicam apenas o hash (SHA-256 + salt). Os **nomes** dos recipientes
> aparecem nas páginas de claim, que é o comportamento padrão de qualquer plataforma
> de badges (Credly, Canvas etc.).

## Fluxo por evento

**1. Criar o badge do evento**

```
python scripts/issue.py init web-summit-2026 \
  --name "TDSIG Web Summit 2026 — Completion" \
  --description "Awarded for full attendance and completion of the TDSIG Web Summit 2026." \
  --criteria "Attended all live sessions and submitted the post-summit reflection task."
```

**2. Fazer upload da arte do evento**

Coloque o design do badge em `badges/web-summit-2026/image.png`.
Cada evento tem sua pasta e sua arte — não há design compartilhado.
Recomendado: PNG quadrado, 600×600 px ou maior, fundo transparente.

**3. Emitir**

Prepare um CSV com cabeçalho `name,email` (colunas opcionais: `issuedOn` no formato
AAAA-MM-DD e `evidence` com URL de evidência). Depois:

```
python scripts/issue.py issue web-summit-2026 recipientes.csv --date 2026-10-30
```

O script gera, para cada pessoa:

| Saída | O que é |
|---|---|
| `assertions/<evento>/<id>.json` | A credencial verificável (hosted assertion) |
| `issued/<evento>/<id>.png` | O PNG do evento com a credencial "baked" dentro do arquivo |
| `claims/<evento>/<id>.html` | Página pública de compartilhamento, com botão de LinkedIn |
| `out/<evento>-links.csv` | Planilha com nome, e-mail e link de claim — pronta para mala direta |

**4. Publicar**

```
git add -A && git commit -m "issue: web-summit-2026" && git push
```

As credenciais ficam ativas assim que o Pages publicar (1–2 min).
Envie a cada pessoa o `claim_url` da planilha `out/<evento>-links.csv`
(Gmail + mala direta, ou a ferramenta de e-mail que preferirem).

## O que o recipiente pode fazer

- **Compartilhar** a página de claim (funciona como a página de badge do Credly);
- **Adicionar ao LinkedIn** com um clique (seção Licenças e certificados);
- **Baixar o PNG "baked"** e importá-lo em qualquer backpack compatível com
  Open Badges 2.0 (ex.: Canvas Badges, gratuito) — a credencial viaja dentro da imagem;
- **Verificar** a credencial pelo link do JSON no rodapé da página.

## Reemissão e correções

- Rodar `issue` de novo com o mesmo CSV **sobrescreve** as mesmas credenciais
  (os IDs são estáveis por e-mail + evento) — é seguro para corrigir nome ou data.
- Para revogar um badge, apague o JSON da assertion e faça push: no modelo hosted,
  credencial sem arquivo público = credencial inválida.

## LGPD, em resumo

- E-mails: nunca publicados; apenas hash com salt.
- Nomes: publicados na página de claim (prática padrão do ecossistema).
  Se alguém pedir remoção, apague o HTML e o JSON daquela pessoa e faça push.
- O CSV de recipientes e a pasta `out/` são operacionais: **não** os versione
  (já estão no `.gitignore`).
