# Publicar o ALL WIN STUDIO na Oracle Cloud, de graça

A Oracle oferece para sempre, sem cobrança, uma máquina com 4 processadores e 24 GB de memória (plano Always Free). Ela pede cartão no cadastro só para confirmar identidade.

Dica para o iPhone: o painel da Oracle funciona melhor com **Aa > Solicitar site para computador** no Safari.

## 1. Criar a conta

1. Abra **oracle.com/cloud/free** e toque em **Start for free**.
2. Preencha seus dados. Em **Home Region**, escolha **Brazil East (Sao Paulo)**. Essa escolha não muda depois.
3. Confirme o e-mail, crie a senha e cadastre o cartão. A Oracle pode fazer uma verificação de valor pequeno, que é devolvida.
4. Espere a mensagem de que a conta está pronta. Às vezes leva alguns minutos.

## 2. Liberar o site na rede da Oracle

A rede da Oracle vem fechada. Precisamos abrir as portas do site.

1. No menu (☰), vá em **Networking > Virtual cloud networks**.
2. Se não houver nenhuma rede, toque em **Start VCN Wizard > Create VCN with Internet Connectivity**, dê o nome `allwin` e crie.
3. Abra a rede > **Security Lists** (ou aba **Security**) > **Default Security List**.
4. Toque em **Add Ingress Rules** e preencha:
   * **Source CIDR**: `0.0.0.0/0`
   * **Destination Port Range**: `80,443`
5. Salve.

## 3. Criar a máquina com o estúdio

1. No menu (☰), vá em **Compute > Instances > Create instance**.
2. Nome: `allwin-studio`.
3. **Image and shape**:
   * **Image**: troque para **Ubuntu**, versão **24.04** (Canonical Ubuntu 24.04).
   * **Shape**: troque para **Ampere > VM.Standard.A1.Flex**, com **4 OCPUs** e **24 GB** de memória. Deve aparecer o selo **Always Free-eligible**.
4. **Networking**: deixe a rede `allwin` e marque **Assign a public IPv4 address**.
5. **SSH keys**: escolha **No SSH keys**. O estúdio não precisa.
6. Abra **Show advanced options > Management**. Em **Cloud-init script**, escolha **Paste cloud-init script** e cole o roteiro do arquivo [`instalar.sh`](instalar.sh).
7. Antes de criar, troque `TROQUEPELASUASENHA` pela senha que você vai usar para entrar no estúdio. Use só letras e números.
8. Toque em **Create**.

Se aparecer **Out of capacity**, a Oracle está sem vaga naquele momento. Tente de novo mais tarde, ou troque o **Availability domain**.

## 4. Abrir o estúdio

1. Na página da instância, copie o **Public IP address**, por exemplo `129.151.10.20`.
2. Troque os pontos por traços e adicione `.sslip.io`. O endereço fica assim: **https://129-151-10-20.sslip.io**
3. A primeira instalação leva de 15 a 25 minutos. Se a página não abrir, espere mais um pouco.
4. No Safari: **Compartilhar > Adicionar à Tela de Início**.

## Bom saber

* O estúdio se atualiza sozinho: a cada 30 minutos ele confere se algo mudou no GitHub.
* A Oracle pode recolher máquinas grátis que passam muitos dias paradas, quase sem uso. Usar o estúdio de vez em quando evita isso.
* Os vídeos ficam guardados 10 dias e depois são apagados para o disco não encher.
