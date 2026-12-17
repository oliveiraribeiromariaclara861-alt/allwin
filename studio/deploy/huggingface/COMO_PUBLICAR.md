# Publicar o ALL WIN STUDIO no Hugging Face (exige assinatura PRO)

Atenção: desde 2026 o Hugging Face cobra a assinatura PRO para rodar espaços Docker como o estúdio. Para um caminho gratuito, veja `../oracle/COMO_PUBLICAR.md`.
Tempo total: uns 20 minutos, quase todos esperando o Hugging Face montar o estúdio.

## 1. Criar a conta no Hugging Face

1. Abra **huggingface.co** no Safari e toque em **Sign Up**.
2. Crie a conta com seu e-mail e confirme pelo link que chegar.

## 2. Criar a chave de publicação

1. No Hugging Face, toque na sua foto e vá em **Settings**.
2. Entre em **Access Tokens** e toque em **Create new token**.
3. Escolha o tipo **Write**, dê o nome `allwin-github` e crie.
4. Copie a chave que aparece. Ela só aparece uma vez.

## 3. Guardar as chaves no GitHub

1. Abra o repositório `allwin` no GitHub pelo Safari. Se o menu ficar escondido, use **Aa > Solicitar site para computador**.
2. Vá em **Settings > Secrets and variables > Actions**.
3. Toque em **New repository secret** e crie estes três:

| Nome | O que colar |
| --- | --- |
| `HF_TOKEN` | a chave copiada no passo 2 |
| `STUDIO_ACCESS_CODE` | o código que você vai digitar para entrar no estúdio, com pelo menos 6 caracteres |
| `STUDIO_SECRET_KEY` | qualquer frase longa e aleatória, só para assinar o seu acesso no iPhone |

Opcional: `ANTHROPIC_API_KEY`, se um dia quiser ligar a IA de visão (essa é paga por vídeo).

## 4. Publicar

1. No GitHub, abra a aba **Actions**.
2. Toque em **Publicar ALL WIN STUDIO no Hugging Face** e depois em **Run workflow**.
3. Em um ou dois minutos o GitHub termina a parte dele. Abra a execução e procure a linha **Endereço para abrir no iPhone**.
4. O Hugging Face leva de 5 a 15 minutos para montar o estúdio na primeira vez. Dá para acompanhar em huggingface.co, no espaço `allwin-studio`, enquanto aparece **Building**.

Depois disso, toda mudança no estúdio que entrar na branch principal é publicada sozinha.

## 5. Colocar na tela do iPhone

1. Abra o endereço (algo como `https://seuusuario-allwin-studio.hf.space`) no Safari.
2. Toque em **Compartilhar > Adicionar à Tela de Início**.
3. Entre com o seu código.

## Bom saber sobre o plano gratuito

* A máquina tem 2 processadores. Um vídeo de 1 minuto fica pronto em uns 5 a 8 minutos.
* Depois de uns dois dias sem uso, o estúdio adormece. Na próxima visita ele acorda sozinho em alguns minutos.
* Quando ele reinicia, os vídeos guardados somem. Salve o resultado no iPhone assim que ficar pronto. Por isso os vídeos ficam guardados só 3 dias.
* O espaço fica público para que o endereço abra direto no iPhone, mas só entra quem tem o seu código. Seus vídeos só são entregues para quem entrou com o código.
