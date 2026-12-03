# Perfis de teste - Tio da Perua

## Atalho: tudo de uma vez no Codespace

Na raiz do repositorio do backend, com os secrets `JWT_SECRET_BASE64`, `ADMIN_EMAIL` e `ADMIN_PASSWORD` configurados no Codespaces:

```bash
bash scripts/preparar-ambiente-teste.sh
```

O script sobe a API se ela ainda nao estiver no ar (log em `/tmp/tiodaperua-backend.log`), instala o Python 3 se faltar, cria os perfis (`seed_perfis.py`) e monta o cenario de uso (`seed_cenario.py`, secao "Cenario de uso" abaixo). Pode rodar de novo quando quiser: nada e duplicado.

| Opcao | Efeito |
|---|---|
| `--so-perfis` | So cria as contas, sem viagens nem cenario. |

Se a API ja estiver rodando em outro terminal, o script so roda as seeds. `GPS_CONSENT_VERSION` e `TERMS_VERSION` recebem `teste-codespace` quando nao estao definidas; se a API ja estava no ar sem `GPS_CONSENT_VERSION`, o cenario avisa e segue sem GPS.

## Cenario de uso (`seed_cenario.py`)

Roda sobre as contas abaixo e deixa o app pronto para testar:

| Conta | O que encontrar |
|---|---|
| `motorista.vinculado@...` (Paulo Roberto Gomes) | Vinculado aos dois colegios da Rua Frei João, com viagens a iniciar: **Manha ida** e **Manha volta**, cada uma com Odon Cavalcanti e Colegio Abaco. |
| `motorista.sem.vinculo@...` (Anderson Rocha Mendes) | Documentos enviados para revisao (CNH, vistoria, licenciamento), sem vinculo com escolas e sem viagens. |
| `responsavel.1@...` (Fernanda Souza Ribeiro) | Aluno Lucas na Odon Cavalcanti, sem vinculo com motoristas. |
| `responsavel.2@...` (Marcelo Tavares Nogueira) | Sofia (Odon Cavalcanti) e Bruno (Colegio Abaco), ambos convidados e aceitos nas viagens do motorista vinculado. |
| `responsavel.3@...` (Juliana Freitas Cardoso) | Heloisa (Odon Cavalcanti) e Miguel (Colegio Abaco), ambos convidados e aceitos nas viagens do motorista vinculado. |
| ADMIN (`ADMIN_EMAIL`) | Documentos do motorista vinculado ja revisados. |

Este diretorio recria, pela API, cenarios coerentes em Sao Paulo: escolas, motorista e responsaveis ficam na mesma regiao (Ipiranga, perto da Fatec Ipiranga, R. Frei Joao, 59).

## O que e criado

Escolas (ambas a no maximo 1 km da Fatec Ipiranga):

| Escola | Endereco | CNPJ ficticio |
|---|---|---|
| Escola Estadual Professor Odon Cavalcanti | CEP 04278-060 (aprox. 665 m) | 15.881.399/0001-34 |
| Colegio Abaco | Av. Presidente Tancredo Neves, 180 (aprox. 440 m) | 86.987.973/0001-81 |

Motoristas (endereco operacional: R. Frei Joao, 59):

| Motorista | Veiculo | Vinculos escolares |
|---|---|---|
| Paulo Roberto Gomes | Mercedes-Benz Sprinter | Odon Cavalcanti e Colegio Abaco (aceitos) |
| Anderson Rocha Mendes | Renault Master | Nenhum |

Responsaveis e dependentes: 3 responsaveis e 5 alunos, conforme a tabela de cenario acima. Apenas Sofia, Bruno, Heloisa e Miguel estao nas viagens a iniciar do motorista vinculado; Lucas nao tem vinculo com motoristas.

Credenciais (senha igual para todas, definida em `dados.json`). O seed grava a lista completa em `scripts/seed-perfis-teste/credenciais.txt`, que esta no `.gitignore`:

- Senha: campo `senhaPadrao` em `dados.json`
- Escolas: `escola-odon@teste.tiodaperua.com.br`, `escola-abaco@teste.tiodaperua.com.br`
- Motoristas: `motorista.vinculado@teste.tiodaperua.com.br`, `motorista.sem.vinculo@teste.tiodaperua.com.br`
- Responsaveis: `responsavel.1@...`, `responsavel.2@...`, `responsavel.3@...` (dominio `teste.tiodaperua.com.br`)

## Arquivos

- `dados.json`: fonte de verdade de todos os perfis (nomes, CPF, CNPJ, CNH, placas, enderecos, periodos). Edite aqui para mudar os dados.
- `seed_perfis.py`: cria os perfis pela API usando apenas a biblioteca padrao do Python 3, e grava `credenciais.txt`.
- `credenciais.txt`: gerado pelo seed (nao versionado).
- `README.md`: este tutorial.

## Passo a passo em um Codespace novo

1. Permissao do Maven wrapper (se aparecer `Permission denied`):

   ```bash
   chmod +x mvnw
   git update-index --chmod=+x mvnw   # para o git guardar a permissao
   ```

2. Defina as variaveis obrigatorias antes de subir o backend. Gere a chave JWT com:

   ```bash
   export JWT_SECRET_BASE64=$(openssl rand -base64 32)
   export ADMIN_EMAIL=admin@teste.tiodaperua.com.br
   export ADMIN_PASSWORD='Admin@TioDaPerua2026'
   ```

   Sem `JWT_SECRET_BASE64` a aplicacao nao inicia (comportamento intencional). A senha do admin precisa ter 12 caracteres ou mais.

3. Garanta que o PostgreSQL esta rodando em `localhost:5432`, banco `TioDaPerua`, usuario `postgres`, conforme `src/main/resources/application.properties`.

4. Suba a aplicacao (em um terminal):

   ```bash
   ./mvnw spring-boot:run -Dmaven.test.skip=true
   ```

   Ela responde em `http://localhost:8080/TioDaPerua/api`.

5. Em outro terminal, rode o seed:

   ```bash
   python3 scripts/seed-perfis-teste/seed_perfis.py
   ```

   Para outra URL: `python3 scripts/seed-perfis-teste/seed_perfis.py --url http://host:porta/TioDaPerua/api` (ou variavel `TIO_API_URL`).

O script e reexecutavel: contas que ja existem (login valido) sao reaproveitadas e nao sao recriadas. Se ele falhar no meio, corrija a causa e rode de novo.

## Regras que o seed respeita

- CPF e CNPJ tem digito verificador valido e sao unicos.
- Placas no formato `ABC1D23` ou `ABC1234`.
- Os CEPs dos enderecos operacionais (escolas e motoristas) precisam existir no ViaCEP. Se o CEP nao existir, a escola ou o motorista nao e cadastrado. Os enderecos de dependentes aceitam indisponibilidade do ViaCEP (ficam `PENDENTE`).
- Motorista tem idade minima de 18 anos.
- Dependentes nao tem CPF (sao menores de idade).

Os CEPs usados foram conferidos no ViaCEP. Se um CEP deixar de existir no futuro, troque em `dados.json` por outro da mesma rua e bairro.

## Problemas comuns

- `API indisponivel`: o backend nao esta rodando na porta 8080 ou o contexto nao e `/TioDaPerua/api`.
- `CEP nao encontrado no ViaCEP`: troque o CEP em `dados.json` (veja a regra acima).
- `Login ... retornou 500`: geralmente o PostgreSQL nao esta acessivel. Confira os logs do `spring-boot:run`.
- `ModuleNotFoundError` ao rodar o script: o Python do sistema esta incompleto. Use outro Python 3 ou reinstale o pacote da biblioteca padrao do Python.
