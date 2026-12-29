'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const numero = c => (c / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const reais = c => 'R$ ' + numero(c);
const num4 = n => String(n).padStart(4, '0');
const semAcento = s => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
/** Deixa "10 x 15cm", "10×15 cm", "0.7mm" e "Post It" iguais ao que está cadastrado. */
const paraBusca = s => semAcento(s).replace(/×/g, 'x').replace(/(\d)\s*x\s*(?=\d)/g, '$1x').replace(/(\d)\.(?=\d)/g, '$1,')
  .replace(/(\d)\s+(?=(mm|cm|ml|kg|gb|g|l|m)\b)/g, '$1').replace(/[-&/“”]/g, ' ').replace(/\s+/g, ' ').trim();
const PRAZOS = ['Sem entrega', '2 dias úteis', '5 dias úteis', '7 dias úteis', '15 dias úteis'];
const PAGAMENTOS = ['Pix', 'Cartão de crédito', 'Cartão de débito', 'Dinheiro'];
/** Status do orçamento e a classe que dá a cor. */
const STATUS = { 'Venda concluída': 'concluida', 'Aguardando cliente': 'aguardando', 'Não houve interesse': 'sem-interesse', 'Cliente desistiu': 'desistiu' };
const CORES = ['rosa', 'azul', 'amarelo', 'preto'];

/** "1.234,50" -> 123450. Devolve null se não for um valor válido. */
function lerValor(s) {
  s = s.replace(/R\$|\s|%/g, '');
  if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
  else if (/\.\d{3}(\.|$)/.test(s)) s = s.replace(/\./g, '');
  return /^(\d+\.?\d*|\.\d+)$/.test(s) ? Math.round(Number(s) * 100) : null;
}
/** "51984106204" -> "(51) 98410-6204"; com 10 números, "(51) 8410-6204". Funciona também pela metade, enquanto digita. */
function formatarTelefone(s, colado = false) {
  let d = s.replace(/\D/g, '').replace(/^0+/, '');
  if (colado && d.length > 11 && d.startsWith('55')) d = d.slice(2); // +55 do WhatsApp (55 também é DDD)
  d = d.slice(0, 11);
  const meio = d.length > 10 ? 7 : 6;
  return (d && '(' + d.slice(0, 2)) + (d.length > 2 ? ') ' + d.slice(2, meio) : '') + (d.length > meio ? '-' + d.slice(meio) : '');
}
function aoDigitarTelefone(e) {
  const c = e.target, noFim = c.selectionStart === c.value.length;
  let n = c.value.slice(0, c.selectionStart).replace(/\D/g, '').length; // números antes do cursor
  c.value = formatarTelefone(c.value, e.inputType === 'insertFromPaste');
  if (noFim) return;
  let pos = 0;
  while (n && pos < c.value.length) if (/\d/.test(c.value[pos++])) n--;
  c.setSelectionRange(pos, pos);
}
const lerInteiro = s => /^\d+$/.test(s.trim()) && Number(s) > 0 ? Number(s) : null;

let loja, produtos, orc, tela;
const LOTE = 120; // quantos produtos desenhar por vez
let filtroProdutos = { busca: '', cat: '', limite: LOTE };
let alterado = false;

async function api(nome, ...args) {
  try { return await window.pywebview.api[nome](...args); }
  catch (e) { avisar(e.message || String(e), true); throw e; }
}
let tempoAviso;
function avisar(msg, erro = false) {
  const a = $('#aviso');
  a.textContent = msg;
  a.className = 'mostra' + (erro ? ' erro' : '');
  clearTimeout(tempoAviso);
  tempoAviso = setTimeout(() => a.className = '', erro ? 6000 : 3000);
}
function marcar(v) {
  if (v === alterado) return;
  alterado = v;
  window.pywebview.api.marcar_alterado(v);
}

/* ---------- janelas ---------- */
const dlg = $('#dialogo');
function abrir(html, classe = '') {
  if (dlg.open) dlg.close();
  dlg.className = classe;
  dlg.innerHTML = html;
  dlg.showModal();
}
dlg.addEventListener('click', e => { if (e.target.closest('[data-fechar]')) dlg.close(); });
function confirmar(titulo, texto, sim, nao = 'Cancelar') {
  abrir(`<h2>${esc(titulo)}</h2><p>${esc(texto)}</p>
    <div class="acoes"><button class="btn" data-fechar>${nao}</button><button class="btn preto" id="sim">${sim}</button></div>`);
  return new Promise(ok => {
    let r = false;
    $('#sim').onclick = () => { r = true; dlg.close(); };
    // o "close" da janela anterior pode chegar com esta já aberta: esse não conta
    const fechou = () => { if (dlg.open) return; dlg.removeEventListener('close', fechou); ok(r); };
    dlg.addEventListener('close', fechou);
  });
}

/* ---------- navegação ---------- */
let visita = 0; // muda a cada troca de tela: uma resposta atrasada não desenha por cima da tela nova
async function ir(destino, id) {
  if (alterado && !await confirmar('Sair sem salvar?', 'Há alterações que ainda não foram salvas.', 'Sair sem salvar', 'Continuar editando')) return;
  const vez = ++visita;
  const aberto = id ? await api('orcamento', id) : null;
  if (vez !== visita) return; // a pessoa já foi para outra aba
  marcar(false);
  tela = destino;
  $$('nav button').forEach(b => {
    const ativo = b.dataset.tela === (id ? 'lista' : destino);
    b.classList.toggle('ativo', ativo);
    if (ativo) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  if (destino === 'novo') orc = aberto || {
    cliente: '', telefone: '', prazo: '', pagamento: '', obs: '', validade_dias: loja.validade_dias,
    desconto_tipo: 'percentual', desconto_valor: 0, itens: [],
  };
  await { novo: telaEditor, lista: telaLista, precos: telaPrecos, montagem: telaMontagem, opcoes: telaOpcoes }[destino]();
  $('#tela').scrollTop = 0;
}
$$('nav button').forEach(b => b.onclick = () => ir(b.dataset.tela));

/* ---------- novo orçamento ---------- */
const categorias = () => [...new Set(produtos.map(p => p.categoria))];
const opcoesCategoria = () => '<option value="">Todas as categorias</option>' + categorias().map(c => `<option>${esc(c)}</option>`).join('');
function filtrar(busca, cat) {
  const termos = paraBusca(busca).split(' ');
  const codigo = busca.trim(), exato = p => Boolean(codigo) && p.codigo === codigo; // há produtos sem código
  return produtos.filter(p => {
    if (cat && p.categoria !== cat) return false;
    p.indice ??= paraBusca(`${p.nome} ${p.detalhe} ${p.categoria} ${p.codigo || ''} ${p.ean || ''}`);
    return termos.every(t => p.indice.includes(t));
  }).sort((a, b) => exato(b) - exato(a)); // código exato vem primeiro
}
const botaoMais = (total, limite) => total > limite ? `<div class="mais"><span>Mostrando ${limite} de ${total}</span><button class="btn" id="mais-produtos">Mostrar mais</button></div>` : '';
const precoDe = p => (p.linhas.length > 1 ? 'a partir de ' : '') + `<strong>${reais(Math.min(...p.linhas.map(l => l.preco)))}</strong>`;
const faixaDe = (p, qtd) => Math.max(0, p.linhas.findLastIndex(l => l.min <= qtd));
function rotuloFaixa(p, i) {
  const l = p.linhas[i], prox = p.linhas[i + 1];
  if (!prox) return p.linhas.length === 1 ? 'Preço unitário' : `${l.min} ou mais`;
  return prox.min - 1 === l.min ? `${l.min}` : `${l.min} a ${prox.min - 1}`;
}
function contas() {
  const sub = orc.itens.reduce((s, i) => s + i.qtd * i.preco, 0);
  const desc = orc.desconto_tipo === 'percentual'
    ? Math.floor((sub * Math.min(orc.desconto_valor, 10000) + 5000) / 10000) : Math.min(orc.desconto_valor, sub);
  return { sub, desc, total: sub - desc };
}

function telaEditor() {
  $('#tela').innerHTML = `<div class="editor">
    <section class="catalogo">
      <h1>${orc.id ? 'Editar' : 'Novo'} <span>orçamento</span></h1>
      <div class="linha-busca"><input id="busca" type="search" placeholder="Buscar nome ou código" aria-label="Buscar produto">
        <select id="categoria" aria-label="Categoria">${opcoesCategoria()}</select>
        <button class="btn amarelo" id="avulso">+ Item avulso</button></div>
      <div class="rolagem" id="grade"></div>
    </section>
    <section class="cartao resumo">
      <div class="corpo">
        <h2>Resumo ${orc.id ? `<span class="selo">Nº ${num4(orc.id)}</span>` : ''}</h2>
        <div class="dupla">
          <label>Cliente<input data-campo="cliente" maxlength="120" placeholder="Nome"></label>
          <label>Telefone<input data-campo="telefone" maxlength="30" inputmode="tel" placeholder="(51)"></label>
        </div>
        <div class="itens" id="itens"></div>
        <div class="campos">
          <div class="dupla">
            <label>Desconto<div class="desconto"><select id="dtipo" aria-label="Tipo de desconto"><option value="percentual">%</option><option value="valor">R$</option></select>
              <input id="dvalor" placeholder="0,00" aria-label="Desconto"></div></label>
            <label>Validade (dias)<input id="validade" inputmode="numeric"></label>
          </div>
          <div><label>Prazo de entrega<select id="prazo"><option value="">Selecione</option>${PRAZOS.map(p => `<option>${p}</option>`).join('')}<option value="outro">Personalizado</option></select></label>
            <input id="prazo-outro" maxlength="200" placeholder="Digite o prazo" aria-label="Prazo personalizado" hidden></div>
          <fieldset><legend>Pagamento</legend><div class="marcas" id="pagamento"></div></fieldset>
          <label>Observações<textarea data-campo="obs" maxlength="3000"></textarea></label>
        </div>
      </div>
      <div class="rodape"><div id="somas"></div>
        <div class="acoes"><button class="btn" id="salvar">Salvar</button><button class="btn rosa" id="pdf">Salvar e abrir PDF</button></div></div>
    </section></div>`;
  $$('[data-campo]').forEach(c => {
    c.value = orc[c.dataset.campo];
    c.oninput = e => {
      if (c.dataset.campo === 'telefone') aoDigitarTelefone(e);
      orc[c.dataset.campo] = c.value; marcar(true);
    };
  });
  $('#busca').oninput = $('#categoria').onchange = () => desenharGrade();
  $('#busca').onkeydown = e => { // Enter (ou leitor de código de barras) abre o produto encontrado
    if (e.key !== 'Enter') return;
    e.preventDefault();
    e.target.select(); // a próxima leitura substitui esta
    const q = e.target.value.trim(), achados = filtrar(q, $('#categoria').value);
    const p = achados.length === 1 ? achados[0] : q && achados.find(p => p.codigo === q || p.ean === q);
    if (p) dialogoProduto(p);
  };
  $('#avulso').onclick = dialogoAvulso;
  $('#validade').value = orc.validade_dias;
  $('#validade').oninput = e => { orc.validade_dias = lerInteiro(e.target.value); e.target.classList.toggle('invalido', !orc.validade_dias); marcar(true); };
  $('#dtipo').value = orc.desconto_tipo;
  $('#dvalor').value = orc.desconto_valor ? numero(orc.desconto_valor) : '';
  const desconto = () => {
    const v = $('#dvalor').value.trim() ? lerValor($('#dvalor').value) : 0;
    orc.desconto_tipo = $('#dtipo').value;
    const ruim = v === null || (orc.desconto_tipo === 'percentual' && v > 10000);
    $('#dvalor').classList.toggle('invalido', ruim);
    orc.desconto_valor = ruim ? 0 : v;
    marcar(true); desenharSomas();
  };
  $('#dtipo').onchange = $('#dvalor').oninput = desconto;
  $('#prazo').onchange = e => {
    const outro = e.target.value === 'outro';
    orc.prazo = outro ? '' : e.target.value;
    $('#prazo-outro').hidden = !outro;
    $('#prazo-outro').value = '';
    if (outro) $('#prazo-outro').focus();
    marcar(true);
  };
  $('#prazo-outro').oninput = e => { orc.prazo = e.target.value; marcar(true); };
  $('#pagamento').onchange = () => { orc.pagamento = $$('#pagamento input:checked').map(c => c.value).join(', '); marcar(true); };
  mostrarPrazo(); mostrarPagamento();
  $('#salvar').onclick = () => salvar(false);
  $('#pdf').onclick = () => salvar(true);
  desenharGrade(); desenharItens();
}

function mostrarPrazo() {
  const outro = orc.prazo && !PRAZOS.includes(orc.prazo);
  $('#prazo').value = outro ? 'outro' : orc.prazo;
  $('#prazo-outro').hidden = !outro;
  $('#prazo-outro').value = outro ? orc.prazo : '';
}
function mostrarPagamento() {
  const marcados = orc.pagamento.split(', ').filter(Boolean);
  // um texto diferente (sugestão escrita no produto) vira mais uma opção, para não se perder
  $('#pagamento').innerHTML = [...new Set([...PAGAMENTOS, ...marcados])].map(p =>
    `<label><input type="checkbox" value="${esc(p)}"${marcados.includes(p) ? ' checked' : ''}>${esc(p)}</label>`).join('');
}

function desenharGrade(limite = LOTE) {
  const achados = filtrar($('#busca').value, $('#categoria').value);
  const grupos = Map.groupBy(achados.slice(0, limite), p => p.categoria);
  $('#grade').innerHTML = [...grupos].map(([cat, ps]) => `<h2>${esc(cat)}</h2><div class="cartao lista">` + ps.map(p =>
    `<div class="produto" data-id="${p.id}"><button class="abrir"><span class="cod">${esc(p.codigo || '–')}</span>
      <span class="nome">${esc(p.nome)}${p.detalhe ? `<small>${esc(p.detalhe)}</small>` : ''}</span><span class="valor">${precoDe(p)}</span></button><button class="mais-um" title="Adicionar 1" aria-label="Adicionar 1 ${esc(p.nome)}">+</button></div>`).join('') + '</div>').join('') + botaoMais(achados.length, limite)
    || `<div class="vazio"><strong>Nenhum produto encontrado</strong>Use “Item avulso” para algo fora da lista.</div>`;
  $$('.produto').forEach(el => {
    const p = produtos.find(p => p.id === Number(el.dataset.id));
    $('.abrir', el).onclick = () => dialogoProduto(p);
    $('.mais-um', el).onclick = () => adicionarUm(p);
  });
  if ($('#mais-produtos')) $('#mais-produtos').onclick = () => desenharGrade(limite + LOTE);
  if (limite === LOTE) $('#grade').scrollTop = 0;
}

function dialogoProduto(p) {
  const faixa = p.tipo === 'faixa';
  let escolhida = faixa || p.linhas.length === 1 ? 0 : -1;
  abrir(`<form method="dialog"><h2 class="pilula ${p.cor}">${esc(p.nome)}${p.detalhe ? `<small>${esc(p.detalhe)}</small>` : ''}</h2>
    <div class="tabela">${p.linhas.map((l, i) => faixa
      ? `<div class="l"><span>${rotuloFaixa(p, i)}</span><strong>${reais(l.preco)}</strong></div>`
      : `<button type="button" class="l"><span>${esc(l.rotulo)}</span><strong>${reais(l.preco)}</strong></button>`).join('')}</div>
    <div class="quanto"><label>Quantidade<input id="qtd" value="1" inputmode="numeric" autocomplete="off"></label><div id="conta"></div></div>
    <div class="acoes"><button type="button" class="btn" data-fechar>Cancelar</button><button class="btn rosa" id="add">Adicionar</button></div></form>`);
  const qtd = $('#qtd', dlg);
  const atualizar = () => {
    const n = lerInteiro(qtd.value);
    if (faixa) escolhida = faixaDe(p, n || 1);
    $$('.l', dlg).forEach((l, i) => l.classList.toggle('ativo', i === escolhida));
    const l = p.linhas[escolhida];
    $('#add').disabled = !n || !l;
    $('#conta').innerHTML = !l ? 'Escolha uma opção acima' : !n ? 'Informe a quantidade' : `${n} × ${reais(l.preco)}<strong>${reais(n * l.preco)}</strong>`;
  };
  $$('button.l', dlg).forEach((b, i) => b.onclick = () => { escolhida = i; atualizar(); qtd.select(); });
  qtd.oninput = atualizar;
  $('form', dlg).onsubmit = () => {
    const l = p.linhas[escolhida];
    adicionarProduto(p, l, lerInteiro(qtd.value));
  };
  atualizar(); qtd.focus(); qtd.select();
}

function dialogoAvulso() {
  abrir(`<form method="dialog"><h2 class="pilula amarelo">Item avulso<small>Para algo que não está na tabela</small></h2>
    <div class="campos"><label>Descrição<input id="adesc" maxlength="200"></label>
    <div class="dupla"><label>Preço unitário (R$)<input id="apreco" placeholder="0,00"></label><label>Quantidade<input id="aqtd" value="1" inputmode="numeric"></label></div>
    <div class="acoes"><button type="button" class="btn" data-fechar>Cancelar</button><button class="btn rosa" id="add" disabled>Adicionar</button></div></div></form>`);
  const ler = () => ({ produto_id: null, descricao: $('#adesc').value.trim(), detalhe: '', qtd: lerInteiro($('#aqtd').value), preco: lerValor($('#apreco').value), preco_manual: 1 });
  $('form', dlg).oninput = () => { const i = ler(); $('#add').disabled = !i.descricao || !i.qtd || i.preco === null; };
  $('form', dlg).onsubmit = () => adicionar(ler());
  $('#adesc').focus();
}

function adicionarProduto(p, l, qtd) {
  adicionar({ produto_id: p.id, descricao: p.nome, detalhe: [p.detalhe, l.rotulo].filter(Boolean).join(' · '), qtd, preco: l.preco, preco_manual: 0 });
  if (p.prazo && !orc.prazo) { orc.prazo = p.prazo; mostrarPrazo(); }
  if (p.pagamento && !orc.pagamento) { orc.pagamento = p.pagamento; mostrarPagamento(); }
}
/** Botão + da lista: soma 1 ao item que já está no orçamento ou cria um novo. */
function adicionarUm(p) {
  if (p.tipo !== 'faixa' && p.linhas.length > 1) return dialogoProduto(p); // precisa escolher a opção
  const n = orc.itens.findIndex(i => i.produto_id === p.id);
  if (n < 0) return adicionarProduto(p, p.linhas[0], 1);
  const i = orc.itens[n];
  i.qtd++;
  if (p.tipo === 'faixa' && !i.preco_manual) i.preco = p.linhas[faixaDe(p, i.qtd)].preco;
  marcar(true); desenharItens();
  $$('.item')[n].scrollIntoView({ block: 'nearest' });
}

function adicionar(item) {
  orc.itens.push(item);
  marcar(true); desenharItens();
  $('.item:last-child').scrollIntoView({ block: 'nearest' });
}

function desenharItens() {
  $('#itens').innerHTML = orc.itens.map(i => `<div class="item"><header><div>${esc(i.descricao)}${i.detalhe ? `<small>${esc(i.detalhe)}</small>` : ''}</div>
      <button class="x" title="Remover item" aria-label="Remover item">×</button></header>
    <div class="conta"><input class="qtd" inputmode="numeric" aria-label="Quantidade" value="${i.qtd}"> × R$ <input class="preco" aria-label="Preço unitário" value="${numero(i.preco)}"><strong></strong></div></div>`).join('')
    || '<div class="vazio"><strong>Nenhum item ainda</strong>Clique em um produto ao lado para adicionar.</div>';
  $$('.item').forEach((el, n) => {
    const i = orc.itens[n], qtd = $('.qtd', el), preco = $('.preco', el);
    const total = () => { $('strong', el).textContent = reais(i.qtd * i.preco); desenharSomas(); };
    $('.x', el).onclick = () => { orc.itens.splice(n, 1); marcar(true); desenharItens(); };
    qtd.oninput = () => {
      const v = lerInteiro(qtd.value);
      qtd.classList.toggle('invalido', !v);
      i.qtd = v || 0; // 0 é recusado ao salvar
      const p = produtos.find(p => p.id === i.produto_id);
      if (v && p?.tipo === 'faixa' && !i.preco_manual) { i.preco = p.linhas[faixaDe(p, v)].preco; preco.value = numero(i.preco); }
      marcar(true); total();
    };
    preco.oninput = () => {
      const v = lerValor(preco.value);
      preco.classList.toggle('invalido', v === null);
      if (v !== null) { i.preco = v; i.preco_manual = 1; }
      marcar(true); total();
    };
    total();
  });
  desenharSomas();
}
function desenharSomas() {
  const { sub, desc, total } = contas();
  $('#somas').innerHTML = (desc ? `<div class="soma"><span>Subtotal</span><span>${reais(sub)}</span></div><div class="soma"><span>Desconto</span><span>- ${reais(desc)}</span></div>` : '')
    + `<div class="total">Total <strong>${reais(total)}</strong></div>`;
}

async function salvar(comPdf) {
  const ruim = $('.resumo .invalido');
  if (ruim) { ruim.focus(); return avisar('Corrija o campo marcado em vermelho.', true); }
  const botoes = $$('.rodape button');
  botoes.forEach(b => b.disabled = true);
  try {
    if (alterado || !orc.id) {
      orc = await api('salvar_orcamento', orc);
      marcar(false);
      telaEditor(); // se o PDF falhar, o orçamento continua na tela para tentar de novo
    }
    const { id } = orc, vez = visita;
    if (comPdf) await api('gerar_pdf', id);
    if (vez === visita) await ir('novo'); // salvo: o resumo volta vazio para o próximo
    avisar(comPdf ? `Orçamento Nº ${num4(id)} salvo. PDF em Documentos › ACTools › Orçamentos` : `Orçamento Nº ${num4(id)} salvo`);
  } catch { /* o aviso já foi mostrado */ }
  finally { $$('.rodape button').forEach(b => b.disabled = false); }
}

/* ---------- orçamentos salvos ---------- */
async function telaLista() {
  const vez = visita;
  let todos = await api('orcamentos');
  if (vez !== visita) return;
  $('#tela').innerHTML = `<div class="pagina"><div class="topo"><h1>Orçamentos <span>salvos</span></h1><button class="btn" id="pasta">Mostrar a pasta</button><input class="busca" type="search" placeholder="Buscar cliente, item ou número" aria-label="Buscar"></div><div class="cartao painel"><div class="rolagem linhas"></div></div></div>`;
  const desenhar = () => {
    const q = semAcento($('.busca').value.trim());
    const lista = todos.filter(o => semAcento(`${num4(o.id)} ${o.cliente} ${o.telefone} ${o.resumo} ${o.status}`).includes(q));
    $('.linhas').innerHTML = lista.map(o => `<div class="linha orc" data-id="${o.id}"><strong>${num4(o.id)}</strong>
      <div class="nome">${esc(o.cliente || 'Sem nome')}<small>${esc(o.resumo)}</small></div><span>${new Date(o.criado_em).toLocaleDateString('pt-BR')}</span>
      <select class="status ${STATUS[o.status] || ''}" aria-label="Status do orçamento ${num4(o.id)}"><option value="">Sem status</option>${Object.keys(STATUS).map(s => `<option${s === o.status ? ' selected' : ''}>${s}</option>`).join('')}</select>
      <span class="valor">${reais(o.total)}</span><div class="botoes"><button class="btn" data-a="editar">Editar</button><button class="btn rosa" data-a="pdf">PDF</button><button class="btn" data-a="excluir">Excluir</button></div></div>`).join('')
      || `<div class="vazio"><strong>${todos.length ? 'Nada encontrado' : 'Nenhum orçamento salvo'}</strong>${todos.length ? 'Tente outro nome ou número.' : 'Os orçamentos que você salvar aparecem aqui.'}</div>`;
  };
  $('#pasta').onclick = () => api('abrir_pasta');
  $('.busca').oninput = desenhar;
  $('.linhas').onchange = async e => {
    const s = e.target, o = todos.find(o => o.id === Number(s.closest('.linha').dataset.id));
    const novo = s.value;
    try { await api('mudar_status', o.id, novo); o.status = novo; avisar(`Orçamento Nº ${num4(o.id)}: ${novo || 'sem status'}`); }
    catch { s.value = o.status; } // o aviso já foi mostrado
    s.className = `status ${STATUS[o.status] || ''}`;
  };
  $('.linhas').onclick = async e => {
    const b = e.target.closest('[data-a]');
    if (!b) return;
    const id = Number(b.closest('.linha').dataset.id);
    if (b.dataset.a === 'editar') return ir('novo', id);
    if (b.dataset.a === 'pdf') { b.disabled = true; try { await api('gerar_pdf', id); } finally { b.disabled = false; } return; }
    if (await confirmar(`Excluir o orçamento Nº ${num4(id)}?`, 'Ele será apagado e não dá para recuperar.', 'Excluir')) {
      await api('excluir_orcamento', id);
      todos = todos.filter(o => o.id !== id); // continua na mesma busca
      desenhar(); avisar(`Orçamento Nº ${num4(id)} excluído`);
    }
  };
  desenhar();
}

/* ---------- produtos ---------- */
function telaPrecos() {
  const f = filtroProdutos;
  if (!categorias().includes(f.cat)) f.cat = '';
  $('#tela').innerHTML = `<div class="pagina"><div class="topo"><h1>Meus <span>produtos</span></h1><button class="btn" id="opcoes">Gerenciar lista</button><button class="btn rosa" id="novo">+ Novo produto</button></div>
    <div class="filtros"><input type="search" id="busca" placeholder="Nome, código ou código de barras" aria-label="Buscar produto">
      <select id="categoria" aria-label="Categoria">${opcoesCategoria()}</select><span id="quantos"></span></div>
    <div class="cartao painel"><div class="rolagem linhas"></div></div></div>`;
  const desenhar = () => {
    const achados = filtrar(f.busca, f.cat);
    $('#quantos').textContent = `${achados.length} ${achados.length === 1 ? 'produto' : 'produtos'}`;
    $('.linhas').innerHTML = achados.slice(0, f.limite).map(p => `<div class="linha prod" data-id="${p.id}"><span class="cod">${esc(p.codigo || '–')}</span>
      <div class="nome">${esc(p.nome)}<small>${esc([p.categoria, p.detalhe].filter(Boolean).join(' · '))}</small></div><span class="valor">${precoDe(p)}</span>
      <div class="botoes"><button class="btn rosa" data-a="editar">Editar</button><button class="btn" data-a="excluir">Excluir</button></div></div>`).join('') + botaoMais(achados.length, f.limite)
      || (produtos.length ? '<div class="vazio"><strong>Nenhum produto encontrado</strong>Tente outro nome ou código.</div>'
        : '<div class="vazio"><strong>Nenhum produto cadastrado</strong>Crie um produto novo ou importe uma planilha em Gerenciar lista.</div>');
  };
  $('#busca').value = f.busca; $('#categoria').value = f.cat;
  $('#busca').oninput = e => { f.busca = e.target.value; f.limite = LOTE; desenhar(); $('.linhas').scrollTop = 0; };
  $('#categoria').onchange = e => { f.cat = e.target.value; f.limite = LOTE; desenhar(); $('.linhas').scrollTop = 0; };
  $('#opcoes').onclick = dialogoOpcoes;
  $('#novo').onclick = () => dialogoEditar({ nome: '', detalhe: '', codigo: '', ean: '', categoria: f.cat, prazo: '', pagamento: '', cor: 'rosa', tipo: 'faixa', linhas: [{ min: 1, preco: null }] });
  $('.linhas').onclick = e => {
    if (e.target.closest('#mais-produtos')) { f.limite += LOTE; return desenhar(); }
    const b = e.target.closest('[data-a]');
    if (!b) return;
    const p = produtos.find(p => p.id === Number(b.closest('.linha').dataset.id));
    if (b.dataset.a === 'editar') dialogoEditar(p); else excluirProduto(p);
  };
  desenhar();
}
function dialogoOpcoes() {
  abrir(`<h2>Gerenciar lista</h2><div class="opcoes">
    <button data-p="importar"><strong>Importar planilha</strong>Adiciona produtos novos e atualiza os que já existem</button>
    <button data-p="exportar"><strong>Exportar produtos</strong>Salva todos os seus produtos em uma planilha</button>
    <button data-p="modelo"><strong>Baixar planilha modelo</strong>Planilha vazia, com exemplos de como preencher</button>
    <button data-p="apagar" class="perigo"${produtos.length ? '' : ' disabled'}><strong>Apagar todos os produtos</strong>Pede confirmação antes de apagar</button></div>
    <div class="acoes"><button class="btn" data-fechar>Fechar</button></div>`);
  $$('[data-p]', dlg).forEach(b => b.onclick = async () => {
    dlg.close();
    if (b.dataset.p === 'importar') return importarPlanilha();
    if (b.dataset.p === 'apagar') return apagarProdutos();
    const nome = await api(b.dataset.p === 'modelo' ? 'exportar_modelo' : 'exportar_planilha');
    if (nome) avisar(`Planilha salva: ${nome}`);
  });
}
/** Duas etapas: o aviso e depois digitar a palavra. Um clique sem querer, ou um Enter, não apaga nada. */
async function apagarProdutos() {
  const n = produtos.length, quantos = n === 1 ? 'o único produto cadastrado' : `todos os ${n} produtos`;
  if (!await confirmar('Apagar todos os produtos?', `Você vai apagar ${quantos}. Os orçamentos já salvos não mudam. Se quiser guardar a lista, cancele e use “Exportar produtos” antes.`, 'Continuar')) return;
  abrir(`<h2>Tem certeza?</h2><p>Esta ação apaga ${quantos} e não dá para desfazer pelo programa.</p>
    <form><label>Para confirmar, digite APAGAR<input id="palavra" autocomplete="off" maxlength="20"></label>
    <div class="acoes" style="margin-top:18px"><button type="button" class="btn preto" data-fechar>Cancelar</button><button class="btn perigo" id="apagar" disabled>Apagar tudo</button></div></form>`);
  const certo = () => $('#palavra').value.trim().toUpperCase() === 'APAGAR';
  $('#palavra').oninput = () => $('#apagar').disabled = !certo();
  $('#palavra').focus();
  $('form', dlg).onsubmit = async e => {
    e.preventDefault();
    if (!certo()) return;
    dlg.close();
    produtos = await api('apagar_produtos');
    filtroProdutos = { busca: '', cat: '', limite: LOTE };
    telaPrecos(); avisar('Todos os produtos foram apagados');
  };
}
async function importarPlanilha() {
  const r = await api('abrir_planilha');
  if (!r) return;
  if (r.erros.length) {
    const max = 8, resto = r.erros.length - max;
    return abrir(`<h2>Corrija a planilha</h2><p>Nada foi importado. Arrume estes pontos no Excel, salve e importe de novo:</p>
      <ul class="erros">${r.erros.slice(0, max).map(e => `<li>${esc(e)}</li>`).join('')}${resto > 0 ? `<li>e mais ${resto}</li>` : ''}</ul>
      <div class="acoes"><button class="btn preto" data-fechar>Entendi</button></div>`, 'larga');
  }
  if (!r.novos && !r.alterados) return avisar('A planilha está igual aos seus produtos. Nada para importar.');
  const partes = [r.novos && `${r.novos} ${r.novos === 1 ? 'produto novo' : 'produtos novos'}`, r.alterados && `${r.alterados} ${r.alterados === 1 ? 'alterado' : 'alterados'}`, r.iguais && `${r.iguais} sem mudança`];
  if (!await confirmar('Importar a planilha?', `${partes.filter(Boolean).join(', ')}. Os produtos que não estão na planilha continuam como estão.`, 'Importar')) return;
  produtos = await api('confirmar_importacao');
  atualizarProdutos(); avisar('Planilha importada');
}
/** Redesenha a lista sem perder a posição da rolagem. */
function atualizarProdutos() {
  if (tela !== 'precos') return; // a pessoa saiu da aba enquanto a planilha era lida
  const y = $('.linhas').scrollTop;
  telaPrecos();
  $('.linhas').scrollTop = y;
}
async function excluirProduto(p) {
  if (!await confirmar(`Excluir “${p.nome}”?`, 'Ele sai da lista de produtos. Os orçamentos já salvos não mudam.', 'Excluir')) return;
  produtos = await api('excluir_produto', p.id);
  atualizarProdutos(); avisar('Produto excluído');
}

function dialogoEditar(p) {
  abrir(`<h2>${p.id ? 'Editar' : 'Novo'} produto</h2><form class="campos">
    <div class="dupla" style="grid-template-columns:1fr 1fr"><label class="inteiro">Nome<input name="nome" maxlength="120"></label><label>Código (opcional)<input name="codigo" maxlength="30"></label><label>Código de barras (opcional)<input name="ean" maxlength="30"></label>
    <label class="inteiro">Detalhe, aparece no orçamento (opcional)<input name="detalhe" maxlength="80"></label>
    <label>Categoria<input name="categoria" list="cats" maxlength="40"></label><div><label>Cor</label><div class="cores">${CORES.map(c => `<input type="radio" name="cor" value="${c}" class="${c}" aria-label="${c}">`).join('')}</div></div></div>
    <datalist id="cats">${categorias().map(c => `<option value="${esc(c)}">`).join('')}</datalist>
    <label>Como é cobrado<select name="tipo"><option value="unico">Preço único</option><option value="faixa">Por unidade, muda conforme a quantidade</option><option value="opcoes">Opções com preço fixo (tamanho, acabamento, pacote)</option></select></label>
    <label id="um-preco">Preço (R$)<input id="preco-unico" placeholder="0,00"></label>
    <div id="varios"><div class="preco-linha"><label id="tit"></label><label>Preço (R$)</label></div><div id="precos"></div><button type="button" class="link" id="mais">+ Adicionar linha</button></div>
    <label>Prazo de entrega sugerido (opcional)<input name="prazo" maxlength="200"></label><label>Pagamento sugerido (opcional)<input name="pagamento" maxlength="300"></label>
    <div class="acoes">${p.id ? '<button type="button" class="btn" id="excluir">Excluir</button>' : ''}<button type="button" class="btn" data-fechar>Cancelar</button><button class="btn rosa">Salvar</button></div></form>`, 'larga');
  const f = $('form', dlg);
  for (const c of ['nome', 'codigo', 'ean', 'detalhe', 'categoria', 'cor', 'tipo', 'prazo', 'pagamento']) f.elements[c].value = p[c] || '';
  const linha = (a = '', preco = null) => {
    const d = document.createElement('div');
    d.className = 'preco-linha';
    d.innerHTML = `<input class="a" maxlength="80" aria-label="Quantidade ou opção"><input class="v" placeholder="0,00" aria-label="Preço"><button type="button" class="x" aria-label="Remover linha">×</button>`;
    $('.a', d).value = a; $('.v', d).value = preco === null ? '' : numero(preco);
    $('.x', d).onclick = () => d.remove();
    $('#precos').append(d);
    return d;
  };
  const titulo = () => {
    const unico = f.elements.tipo.value === 'unico';
    $('#um-preco').hidden = !unico; $('#varios').hidden = unico;
    $('#tit').textContent = f.elements.tipo.value === 'faixa' ? 'A partir de (quantidade)' : 'Opção';
  };
  p.linhas.forEach(l => linha(l.rotulo ?? l.min, l.preco));
  if (p.tipo === 'faixa' && p.linhas.length === 1 && p.linhas[0].min === 1) f.elements.tipo.value = 'unico';
  $('#preco-unico').value = p.linhas[0].preco === null ? '' : numero(p.linhas[0].preco);
  f.elements.tipo.onchange = titulo; titulo();
  $('#mais').onclick = () => $('.a', linha()).focus();
  f.onsubmit = async e => {
    e.preventDefault();
    const tipo = f.elements.tipo.value, faixa = tipo === 'faixa';
    const dados = { ...Object.fromEntries(new FormData(f)), id: p.id, tipo: tipo === 'unico' ? 'faixa' : tipo, linhas: tipo === 'unico' ? [{ min: 1, preco: lerValor($('#preco-unico').value) }] : $$('#precos .preco-linha').map(d => ({
      [faixa ? 'min' : 'rotulo']: faixa ? lerInteiro($('.a', d).value) : $('.a', d).value, preco: lerValor($('.v', d).value) })) };
    // o aviso fica atrás da janela modal, então o erro aparece dentro dela
    try { produtos = await window.pywebview.api.salvar_produto(dados); }
    catch (erro) {
      let m = $('.erro-form', dlg);
      if (!m) { m = document.createElement('div'); m.className = 'erro-form'; m.setAttribute('role', 'alert'); $('.acoes', f).before(m); }
      m.textContent = erro.message; return;
    }
    dlg.close(); atualizarProdutos(); avisar('Produto salvo');
  };
  if (p.id) $('#excluir').onclick = () => excluirProduto(p);
}

/* ---------- montagem de imagens ---------- */
const MODOS = { preencher: 'Preencher', ajustar: 'Ajustar', esticar: 'Esticar', original: 'Tamanho original' };
const MODOS_DICA = { preencher: 'Ocupa toda a peça e corta o que sobra', ajustar: 'Mostra a imagem inteira, com bordas brancas se precisar', esticar: 'Ocupa toda a peça, mas pode deformar a imagem', original: 'Mantém o tamanho do arquivo, no centro da peça' };
const POSICOES = { centro: 'Centro', inicio: 'Topo / esquerda', fim: 'Base / direita' };
let formatos;
/** Continua montado ao trocar de aba. auto: quantidade ainda não digitada pela pessoa. */
const mont = { formato: null, imagens: [], modo: 'preencher', folha: 0 };

/** Desenha a imagem em uma peça, com as mesmas regras de encaixar() em actools/montagem.py. */
function pecaHtml(i, [x, y, w, h]) {
  const deitar = ((i.larg - i.alt) * (w - h) < 0) !== i.girar;
  const [pw, ph] = deitar ? [h, w] : [w, h];
  const cm = v => `calc(var(--cm) * ${v})`;
  const ponto = i.modo === 'preencher' ? { inicio: '0 0', centro: '50% 50%', fim: '100% 100%' }[i.posicao] : '50% 50%';
  const img = i.modo === 'original' ? `width:${cm(i.larg)};height:${cm(i.alt)};left:${cm((pw - i.larg) / 2)};top:${cm((ph - i.alt) / 2)}`
    : `width:100%;height:100%;left:0;top:0;object-fit:${{ preencher: 'cover', ajustar: 'contain', esticar: 'fill' }[i.modo]};object-position:${ponto}`;
  return `<div class="peca" style="left:${cm(x)};top:${cm(y)};width:${cm(w)};height:${cm(h)}"><div style="width:${cm(pw)};height:${cm(ph)};left:${cm((w - pw) / 2)};top:${cm((h - ph) / 2)}${deitar ? ';transform:rotate(90deg)' : ''}"><img src="${i.src}" alt="" style="${img}"></div></div>`;
}
async function telaMontagem() {
  const vez = visita;
  formatos ??= await api('formatos_montagem');
  if (vez !== visita) return;
  mont.formato ??= formatos[0];
  const grupos = [...new Set(formatos.map(f => f.grupo))];
  $('#tela').innerHTML = `<div class="montagem"><section class="ajustes"><div class="topo"><h1>Montagem de <span>imagens</span></h1><button class="btn" id="pasta">Mostrar a pasta</button></div>
    <div class="cartao painel"><div class="rolagem">
      <h2>1. Escolha a medida <small>em centímetros</small></h2>
      <div id="medidas">${grupos.map(g => `<div class="grupo"><h3>${g}</h3><div class="medidas">${formatos.filter(f => f.grupo === g).map(f => `<button data-f="${f.id}"><strong>${f.nome}</strong>${f.pecas.length} por folha</button>`).join('')}</div></div>`).join('')}</div>
      <div class="nota" id="nota"></div>
      <div class="topo-imagens"><h2>2. Adicione as imagens</h2><button class="btn" id="completar">Completar a folha</button><button class="btn rosa" id="adicionar">+ Adicionar</button></div>
      <h3>Encaixe de todas as imagens</h3><div class="modos">${Object.entries(MODOS).map(([m, n]) => `<button data-m="${m}" title="${MODOS_DICA[m]}">${n}</button>`).join('')}</div><div class="dica" id="dica"></div>
      <div id="imagens"></div></div></div></section>
    <aside class="cartao previa"><div class="paginas"><h2>3. Confira</h2><button class="btn" id="antes" aria-label="Folha anterior">‹</button><span id="qual"></span><button class="btn" id="depois" aria-label="Próxima folha">›</button></div>
      <div class="area"><div class="folha"></div></div>
      <button class="btn rosa" id="gerar">Gerar PDF</button><small>Ao imprimir, escolha A4 e tamanho real (100%).</small></aside></div>`;

  const lista = () => mont.imagens.flatMap(i => Array(i.qtd || 0).fill(i));
  const previa = () => {
    const { pecas, linhas } = mont.formato, todas = lista(), folhas = Math.max(1, Math.ceil(todas.length / pecas.length));
    mont.folha = Math.min(mont.folha, folhas - 1);
    const desta = todas.slice(mont.folha * pecas.length, (mont.folha + 1) * pecas.length);
    $('.folha').innerHTML = desta.map((i, n) => pecaHtml(i, pecas[n])).join('')
      + `<svg viewBox="0 0 21 29.7"><path d="${linhas.map(([x1, y1, x2, y2]) => `M${x1} ${y1}L${x2} ${y2}`).join('')}"/></svg>`;
    $('#qual').textContent = `${mont.folha + 1} de ${folhas}`;
    $('#antes').disabled = !mont.folha; $('#depois').disabled = mont.folha === folhas - 1;
    $('#gerar').disabled = !mont.imagens.length;
    $('#completar').disabled = !mont.imagens.length || (todas.length > 0 && todas.length % pecas.length === 0);
  };
  const desenhar = () => {
    // uma imagem só enche a folha; várias entram uma vez cada, até a pessoa mudar
    mont.imagens.forEach(i => { if (i.auto) i.qtd = mont.imagens.length === 1 ? mont.formato.pecas.length : 1; });
    $$('[data-f]').forEach(b => { const v = b.dataset.f === mont.formato.id; b.classList.toggle('ativo', v); b.setAttribute('aria-pressed', v); });
    $$('[data-m]').forEach(b => { const v = mont.imagens.every(i => i.modo === b.dataset.m) && (mont.imagens.length > 0 || mont.modo === b.dataset.m); b.classList.toggle('ativo', v); b.setAttribute('aria-pressed', v); });
    const ativo = $('.modos .ativo');
    $('#dica').textContent = ativo ? MODOS_DICA[ativo.dataset.m] : 'As imagens estão com encaixes diferentes';
    $('#nota').textContent = mont.formato.aviso; $('#nota').hidden = !mont.formato.aviso;
    const opcoes = (o, v) => Object.entries(o).map(([k, n]) => `<option value="${k}"${k === v ? ' selected' : ''}>${n}</option>`).join('');
    $('#imagens').innerHTML = mont.imagens.map((i, n) => `<div class="imagem" data-n="${n}"><img src="${i.src}" alt=""><div class="nome">${esc(i.nome)}</div><button class="x" data-a="tirar" aria-label="Tirar imagem">×</button>
      <div class="controles"><label>Cópias<input class="qtd" inputmode="numeric" maxlength="5" value="${i.qtd || ''}"></label><label>Encaixe<select class="modo">${opcoes(MODOS, i.modo)}</select></label>
      ${i.modo === 'preencher' ? `<label>Parte que aparece<select class="posicao">${opcoes(POSICOES, i.posicao)}</select></label>` : ''}<button class="btn" data-a="girar">Girar</button></div></div>`).join('')
      || '<div class="vazio"><strong>Nenhuma imagem</strong>Adicione uma ou mais imagens para montar a folha.</div>';
    previa();
  };
  $('#pasta').onclick = () => api('abrir_pasta', 'Montagens');
  $('#medidas').onclick = e => {
    const b = e.target.closest('[data-f]');
    if (b) { mont.formato = formatos.find(f => f.id === b.dataset.f); mont.folha = 0; desenhar(); }
  };
  $('.modos').onclick = e => {
    const b = e.target.closest('[data-m]');
    if (b) { mont.modo = b.dataset.m; mont.imagens.forEach(i => i.modo = mont.modo); desenhar(); }
  };
  $('#adicionar').onclick = async () => {
    const r = await api('escolher_imagens');
    mont.imagens.push(...r.imagens.map(i => ({ ...i, qtd: 1, auto: true, modo: mont.modo, posicao: 'centro', girar: false })));
    if (r.erros.length) avisar(r.erros.join(' '), true);
    if (tela === 'montagem') desenhar();
  };
  $('#completar').onclick = () => {
    const cabe = mont.formato.pecas.length, total = lista().length;
    let falta = total ? (cabe - total % cabe) % cabe : cabe;
    mont.imagens.forEach(i => { i.auto = false; i.qtd ||= 0; });
    for (let n = 0; falta; falta--, n++) mont.imagens[n % mont.imagens.length].qtd++;
    desenhar();
  };
  $('#imagens').oninput = e => {
    if (!e.target.matches('.qtd')) return;
    const i = mont.imagens[e.target.closest('.imagem').dataset.n];
    i.qtd = lerInteiro(e.target.value); i.auto = false;
    if (i.qtd > 10000) i.qtd = null;
    e.target.classList.toggle('invalido', !i.qtd);
    previa();
  };
  $('#imagens').onchange = e => {
    const i = mont.imagens[e.target.closest('.imagem').dataset.n];
    if (e.target.matches('.modo')) i.modo = e.target.value;
    else if (e.target.matches('.posicao')) i.posicao = e.target.value;
    else return;
    desenhar();
  };
  $('#imagens').onclick = e => {
    const b = e.target.closest('[data-a]');
    if (!b) return;
    const n = Number(b.closest('.imagem').dataset.n);
    if (b.dataset.a === 'girar') mont.imagens[n].girar = !mont.imagens[n].girar; else mont.imagens.splice(n, 1);
    desenhar();
  };
  $('#antes').onclick = () => { mont.folha--; previa(); };
  $('#depois').onclick = () => { mont.folha++; previa(); };
  $('#gerar').onclick = async e => {
    const ruim = mont.imagens.findIndex(i => !i.qtd);
    if (ruim >= 0) { const c = $$('.qtd')[ruim]; c.classList.add('invalido'); c.focus(); return avisar('Confira a quantidade de cópias.', true); }
    const b = e.target;
    b.disabled = true; b.textContent = 'Gerando...';
    try {
      await api('gerar_montagem', mont.formato.id, mont.imagens.map(({ id, qtd, modo, posicao, girar }) => ({ id, qtd, modo, posicao, girar })));
      avisar('PDF salvo em Documentos › ACTools › Montagens');
    } finally { b.disabled = false; b.textContent = 'Gerar PDF'; }
  };
  desenhar();
}

/* ---------- opções: minha loja e sobre ---------- */
const ABAS = { loja: ['Minha loja', abaLoja], sobre: ['Sobre', abaSobre] };
function telaOpcoes(aba = 'loja') {
  $('#tela').innerHTML = `<div class="pagina"><div class="topo"><h1>Opções</h1></div>
    <div class="abas" role="tablist">${Object.entries(ABAS).map(([a, [nome]]) => `<button role="tab" aria-controls="aba" aria-selected="${a === aba}" class="${a === aba ? 'ativo' : ''}" data-aba="${a}">${ICONES[a]}${nome}</button>`).join('')}</div>
    <div class="cartao painel opcao"><div class="rolagem" id="aba" role="tabpanel"></div></div></div>`;
  $$('[data-aba]').forEach(b => b.onclick = async () => {
    if (b.dataset.aba === aba) return;
    if (alterado && !await confirmar('Sair sem salvar?', 'Há alterações que ainda não foram salvas.', 'Sair sem salvar', 'Continuar editando')) return;
    marcar(false);
    telaOpcoes(b.dataset.aba);
  });
  ABAS[aba][1]();
}
const icone = d => `<svg class="icone" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const ICONES = {
  loja: icone('<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>'),
  sobre: icone('<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>'),
  github: '<svg class="icone cheio" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>',
};
/** Nome e para que serve no programa. */
const PROJETOS = [
  ['Python', 'Linguagem do programa'],
  ['pywebview', 'Janela do programa'],
  ['Microsoft Edge WebView2', 'Exibe as telas'],
  ['SQLite', 'Banco de dados'],
  ['ReportLab', 'Geração dos PDFs'],
  ['Pillow', 'Tratamento das imagens'],
  ['openpyxl', 'Planilhas do Excel'],
  ['Poppins', 'Fonte, por Indian Type Foundry'],
  ['Feather Icons', 'Ícones das abas'],
];
function abaSobre() {
  $('#aba').innerHTML = `<div class="sobre"><img src="icon.png" alt=""><div><strong>AC<span>Tools</span></strong>Orçamentos e montagem de imagens para impressão.</div></div>
    <button class="github" id="github">${ICONES.github}<strong>github.com/alexandregreff</strong></button>
    <h2>Projetos usados</h2><ul class="creditos">${PROJETOS.map(([nome, uso]) => `<li><strong>${nome}</strong>${uso}</li>`).join('')}</ul>
    <p class="dica">Cada projeto pertence aos seus autores e segue a própria licença. O logotipo do GitHub é marca da GitHub, Inc.</p>`;
  $('#github').onclick = () => api('abrir_github');
}
function abaLoja() {
  const campo = (n, r, cl = '') => `<label class="${cl}">${r}<input name="${n}" maxlength="120" value="${esc(loja[n])}"></label>`;
  $('#aba').innerHTML = `<form class="formulario">
    <div class="inteiro">Estes dados aparecem no PDF do orçamento.</div>${campo('nome', 'Nome da loja', 'inteiro')}${campo('telefone', 'Telefone')}${campo('email', 'E-mail')}${campo('instagram', 'Instagram')}${campo('site', 'Site')}
    ${campo('endereco', 'Endereço (opcional)', 'inteiro')}${campo('validade_dias', 'Validade padrão dos orçamentos (dias)')}<button class="btn rosa salvar">Salvar</button></form>`;
  const f = $('#aba form');
  f.oninput = () => marcar(true);
  f.onsubmit = async e => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    loja = await api('salvar_loja', { ...d, validade_dias: lerInteiro(d.validade_dias) });
    marcar(false); avisar('Dados da loja salvos');
  };
}

window.addEventListener('unhandledrejection', e => e.preventDefault()); // api() já avisou na tela
let iniciado = false;
async function iniciar() {
  if (iniciado) return;
  iniciado = true;
  ({ loja, produtos } = await api('iniciar'));
  ir('novo');
}
if (window.pywebview?.api?.iniciar) iniciar();
else window.addEventListener('pywebviewready', iniciar);
