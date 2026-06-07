/* ====================================================
   RAL Color Tool — Preventivatore
   ==================================================== */

// PDF.js worker
if (typeof pdfjsLib !== 'undefined') {
  pdfjsLib.GlobalWorkerOptions.workerSrc =
    'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
}

// ------------------------------------------------------------------ State
const state = {
  file:           null,
  fileType:       null,   // 'image' | 'pdf'
  naturalWidth:   0,      // pixels or PDF points
  naturalHeight:  0,
  analysisCanvas: null,   // downsampled canvas for color analysis
  detectedColors: 0,
  thickness:      null,   // cm (2–10)
  numColors:      1       // user-selected RAL colors
};

// ------------------------------------------------------------------ DOM shortcuts
const $ = id => document.getElementById(id);

const uploadArea          = $('uploadArea');
const fileInput           = $('fileInput');
const uploadPlaceholder   = $('uploadPlaceholder');
const uploadPreviewWrap   = $('uploadPreviewWrap');
const imgPreview          = $('imgPreview');
const pdfCanvas           = $('pdfCanvas');
const pdfFallback         = $('pdfFallback');
const previewName         = $('previewName');
const previewDims         = $('previewDims');
const fileBanner          = $('fileBanner');
const inputWidth          = $('inputWidth');
const inputHeight         = $('inputHeight');
const dimsAreaBox         = $('dimsAreaBox');
const areaVal             = $('areaVal');
const proportionBanner    = $('proportionBanner');
const thicknessGrid       = $('thicknessGrid');
const thicknessNote       = $('thicknessNote');
const colorVal            = $('colorVal');
const colorBanner         = $('colorBanner');
const resultCard          = $('resultCard');
const resultBody          = $('resultBody');

// ------------------------------------------------------------------ STEP 3: Thickness buttons
const THICKNESS_NOTES = {
  2:  'Spessore minimo — ideale per lavorazioni decorative e leggere',
  3:  'Adatto per targhe e insegne di piccolo formato',
  4:  'Buona robustezza per uso interno',
  5:  'Spessore standard per insegne da esterno',
  6:  'Maggiore solidità in ambienti esposti agli agenti atmosferici',
  7:  'Alta resistenza strutturale',
  8:  'Per lavorazioni di grande formato ad alto impatto',
  9:  'Spessore professionale, visibilità elevata',
  10: 'Massimo spessore — lavorazioni premium e monumentali'
};

for (let t = 2; t <= 10; t++) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'thickness-btn';
  btn.dataset.value = t;
  btn.innerHTML = `<span class="thick-val">${t}</span><span class="thick-unit">cm</span>`;
  btn.addEventListener('click', () => selectThickness(t));
  thicknessGrid.appendChild(btn);
}

function selectThickness(val) {
  state.thickness = val;
  document.querySelectorAll('.thickness-btn').forEach(btn => {
    btn.classList.toggle('active', +btn.dataset.value === val);
  });
  thicknessNote.textContent = THICKNESS_NOTES[val] || '';
}

// ------------------------------------------------------------------ STEP 4: Color stepper
$('colorMinus').addEventListener('click', () => {
  if (state.numColors > 1) { state.numColors--; refreshColorStepper(); }
});
$('colorPlus').addEventListener('click', () => {
  if (state.numColors < 10) { state.numColors++; refreshColorStepper(); }
});

function refreshColorStepper() {
  colorVal.textContent = state.numColors;
  runColorCheck();
}

// ------------------------------------------------------------------ File upload
$('browseBtn').addEventListener('click', () => fileInput.click());
$('removeFileBtn').addEventListener('click', resetFile);

fileInput.addEventListener('change', e => {
  if (e.target.files[0]) processFile(e.target.files[0]);
});

uploadArea.addEventListener('dragover', e => {
  e.preventDefault();
  uploadArea.classList.add('drag-over');
});
uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('drag-over'));
uploadArea.addEventListener('drop', e => {
  e.preventDefault();
  uploadArea.classList.remove('drag-over');
  const f = e.dataTransfer.files[0];
  if (f) processFile(f);
});

async function processFile(file) {
  const MAX_MB = 20;
  if (file.size > MAX_MB * 1024 * 1024) {
    showBanner(fileBanner, 'error', `✕ File troppo grande (${(file.size/1024/1024).toFixed(1)} MB). Massimo ${MAX_MB} MB consentiti.`);
    return;
  }

  state.file = file;
  previewName.textContent = file.name;

  if (file.type === 'application/pdf') {
    state.fileType = 'pdf';
    await loadPDF(file);
  } else if (file.type.startsWith('image/')) {
    state.fileType = 'image';
    await loadImage(file);
  } else {
    showBanner(fileBanner, 'error', '✕ Formato non supportato. Usa JPG, PNG, SVG, GIF, WebP o PDF.');
    return;
  }

  uploadPlaceholder.hidden = true;
  uploadPreviewWrap.hidden = false;
}

// ---- Load image ----
function loadImage(file) {
  return new Promise(resolve => {
    const url = URL.createObjectURL(file);
    const img = new Image();

    img.onload = () => {
      state.naturalWidth  = img.naturalWidth;
      state.naturalHeight = img.naturalHeight;

      // Build a small analysis canvas (max 300×300)
      const scale = Math.min(300 / img.naturalWidth, 300 / img.naturalHeight, 1);
      const ac = document.createElement('canvas');
      ac.width  = Math.max(1, Math.floor(img.naturalWidth  * scale));
      ac.height = Math.max(1, Math.floor(img.naturalHeight * scale));
      ac.getContext('2d').drawImage(img, 0, 0, ac.width, ac.height);
      state.analysisCanvas = ac;

      // Show preview
      imgPreview.src = url;
      imgPreview.hidden   = false;
      pdfCanvas.hidden    = true;
      pdfFallback.hidden  = true;

      previewDims.textContent = `${img.naturalWidth} × ${img.naturalHeight} px`;

      analyzeFileColors();
      runProportionCheck();
      resolve();
    };

    img.onerror = () => {
      showBanner(fileBanner, 'error', '✕ Impossibile leggere l\'immagine. Verifica che il file non sia corrotto.');
      resolve();
    };

    img.src = url;
  });
}

// ---- Load PDF ----
async function loadPDF(file) {
  imgPreview.hidden  = true;
  pdfCanvas.hidden   = true;
  pdfFallback.hidden = false;

  if (typeof pdfjsLib === 'undefined') {
    showBanner(fileBanner, 'warning', '⚠ Libreria PDF non disponibile. Controlla la connessione internet e ricarica la pagina.');
    previewDims.textContent = 'Dimensioni non rilevate';
    return;
  }

  try {
    const arrayBuffer = await file.arrayBuffer();
    const pdf  = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
    const page = await pdf.getPage(1);
    const vp1  = page.getViewport({ scale: 1 });

    state.naturalWidth  = vp1.width;
    state.naturalHeight = vp1.height;

    // Dimensions in cm (1 PDF point = 1/72 inch = 0.03528 cm)
    const ptToCm  = 0.03528;
    const wCm = (vp1.width  * ptToCm).toFixed(1);
    const hCm = (vp1.height * ptToCm).toFixed(1);

    // Render for preview and analysis
    const previewScale = Math.min(400 / vp1.width, 280 / vp1.height);
    const vpScaled = page.getViewport({ scale: previewScale });

    pdfCanvas.width  = vpScaled.width;
    pdfCanvas.height = vpScaled.height;
    await page.render({ canvasContext: pdfCanvas.getContext('2d'), viewport: vpScaled }).promise;

    // Build analysis canvas
    const s  = Math.min(300 / pdfCanvas.width, 300 / pdfCanvas.height, 1);
    const ac = document.createElement('canvas');
    ac.width  = Math.max(1, Math.floor(pdfCanvas.width  * s));
    ac.height = Math.max(1, Math.floor(pdfCanvas.height * s));
    ac.getContext('2d').drawImage(pdfCanvas, 0, 0, ac.width, ac.height);
    state.analysisCanvas = ac;

    pdfCanvas.hidden   = false;
    pdfFallback.hidden = true;

    previewDims.textContent = `${wCm} × ${hCm} cm (dimensioni documento PDF)`;

    analyzeFileColors();
    runProportionCheck();

  } catch (err) {
    console.error('PDF error:', err);
    showBanner(fileBanner, 'error', '✕ Errore nel caricamento del PDF. Il file potrebbe essere protetto o danneggiato.');
    previewDims.textContent = 'Dimensioni non rilevate';
  }
}

function resetFile() {
  state.file = state.fileType = state.analysisCanvas = null;
  state.naturalWidth = state.naturalHeight = state.detectedColors = 0;

  fileInput.value     = '';
  imgPreview.src      = '';
  imgPreview.hidden   = true;
  pdfCanvas.hidden    = true;
  pdfFallback.hidden  = true;

  uploadPreviewWrap.hidden = true;
  uploadPlaceholder.hidden = false;

  hideBanner(fileBanner);
  hideBanner(proportionBanner);
  hideBanner(colorBanner);
}

// ------------------------------------------------------------------ Color analysis
function analyzeFileColors() {
  if (!state.analysisCanvas) return;

  const result = quantizeColors(state.analysisCanvas);
  state.detectedColors = result.count;

  // Build swatch row
  const swatches = result.colors.slice(0, 8).map(c =>
    `<span class="color-swatch" style="background:rgb(${c.r},${c.g},${c.b})" title="${c.pct}% dei pixel"></span>`
  ).join('');

  showBanner(
    fileBanner, 'info',
    `🎨 Analisi colori: rilevati circa <strong>${result.count}</strong> colore/i significativo/i nel file. &nbsp;${swatches}`
  );

  runColorCheck();
}

function quantizeColors(canvas) {
  const ctx  = canvas.getContext('2d');
  const { width, height } = canvas;
  const data  = ctx.getImageData(0, 0, width, height).data;
  const total = width * height;
  const Q     = 40; // quantization step — balances anti-aliasing noise vs. real colors
  const map   = new Map();

  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 20) continue; // skip near-transparent pixels

    const key = `${Math.round(data[i]/Q)*Q},${Math.round(data[i+1]/Q)*Q},${Math.round(data[i+2]/Q)*Q}`;
    map.set(key, (map.get(key) || 0) + 1);
  }

  const minPx = total * 0.01; // only count colors covering ≥ 1% of pixels
  const colors = [];

  for (const [key, count] of map) {
    if (count >= minPx) {
      const [r, g, b] = key.split(',').map(Number);
      colors.push({ r, g, b, count, pct: (count / total * 100).toFixed(1) });
    }
  }

  colors.sort((a, b) => b.count - a.count);
  return { count: colors.length, colors };
}

// ------------------------------------------------------------------ Color check
function runColorCheck() {
  if (!state.detectedColors) { hideBanner(colorBanner); return; }

  const sel = state.numColors;
  const det = state.detectedColors;

  if (det > sel + 1) {
    showBanner(colorBanner, 'warning',
      `⚠ Il file sembra contenere circa <strong>${det} colori</strong>, ma ne hai selezionati solo <strong>${sel}</strong>. ` +
      `Verifica il numero per evitare un preventivo non corretto.`
    );
  } else if (det < sel - 1 && det > 0) {
    showBanner(colorBanner, 'info',
      `ℹ Il file mostra circa <strong>${det} colori</strong> mentre ne hai selezionati <strong>${sel}</strong>. ` +
      `Assicurati che tutti i colori RAL previsti siano visibili nell'artwork.`
    );
  } else {
    showBanner(colorBanner, 'success',
      `✓ Il numero di colori selezionato (<strong>${sel}</strong>) è coerente con l'analisi del file.`
    );
  }
}

// ------------------------------------------------------------------ Proportion check
inputWidth.addEventListener('input', onDimsChange);
inputHeight.addEventListener('input', onDimsChange);

function onDimsChange() {
  const w = parseFloat(inputWidth.value);
  const h = parseFloat(inputHeight.value);

  if (w > 0 && h > 0) {
    dimsAreaBox.hidden = false;
    areaVal.textContent = (w * h).toLocaleString('it-IT');
  } else {
    dimsAreaBox.hidden = true;
  }

  runProportionCheck();
}

function runProportionCheck() {
  const w = parseFloat(inputWidth.value);
  const h = parseFloat(inputHeight.value);

  if (!w || !h || !state.naturalWidth || !state.naturalHeight) {
    hideBanner(proportionBanner);
    return;
  }

  const fileRatio = state.naturalWidth / state.naturalHeight;
  const userRatio = w / h;
  const diff = Math.abs(fileRatio - userRatio) / fileRatio;

  if (diff > 0.15) {
    const sugH = (w / fileRatio).toFixed(1);
    const sugW = (h * fileRatio).toFixed(1);
    showBanner(proportionBanner, 'warning',
      `⚠ Le proporzioni inserite (<strong>${w} × ${h} cm</strong>, rapporto ${userRatio.toFixed(2)}) ` +
      `differiscono dal file (rapporto file: ${fileRatio.toFixed(2)}, differenza ${(diff*100).toFixed(0)}%). ` +
      `Per rispettare le proporzioni originali: <strong>${w} × ${sugH} cm</strong> oppure <strong>${sugW} × ${h} cm</strong>.`
    );
  } else {
    showBanner(proportionBanner, 'success',
      `✓ Le proporzioni inserite corrispondono al file (scostamento ${(diff*100).toFixed(1)}%).`
    );
  }
}

// ------------------------------------------------------------------ Banner helpers
function showBanner(el, type, html) {
  el.hidden = false;
  el.className = `banner banner-${type}`;
  el.innerHTML = html;
}
function hideBanner(el) { el.hidden = true; }

// ------------------------------------------------------------------ Form submit
$('quoteForm').addEventListener('submit', e => {
  e.preventDefault();

  const w   = parseFloat(inputWidth.value);
  const h   = parseFloat(inputHeight.value);
  const th  = state.thickness;
  const col = state.numColors;

  if (!state.file) {
    alert('Carica prima il file del logo (Step 1).');
    return;
  }
  if (!w || w <= 0 || !h || h <= 0) {
    alert('Inserisci larghezza e altezza (Step 2).');
    return;
  }
  if (!th) {
    alert('Seleziona lo spessore (Step 3).');
    return;
  }

  const area   = w * h;
  const price  = calculateQuote({ width: w, height: h, area, thickness: th, colors: col });

  renderResult({ width: w, height: h, area, thickness: th, colors: col, price });

  resultCard.hidden = false;
  resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
});

// ------------------------------------------------------------------ Quote calculation
// TODO: inserire la formula di calcolo fornita dal cliente
function calculateQuote({ width, height, area, thickness, colors }) {
  // Restituisce null finché la formula non viene definita
  return null;
}

// ------------------------------------------------------------------ Render result
function renderResult({ width, height, area, thickness, colors, price }) {
  const rows = [
    ['Larghezza',      `${width} cm`],
    ['Altezza',        `${height} cm`],
    ['Area totale',    `${area.toLocaleString('it-IT')} cm²`],
    ['Spessore',       `${thickness} cm`],
    ['Colori RAL',     `${colors}`],
  ];

  const summaryHTML = rows.map(([k, v]) => `
    <div class="result-row">
      <span class="result-key">${k}</span>
      <span class="result-val">${v}</span>
    </div>`).join('');

  const priceHTML = price !== null
    ? `<div class="price-box">
         <span class="price-label">Totale stimato (IVA esclusa)</span>
         <span class="price-amount">€ ${price.toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
       </div>`
    : `<div class="price-pending">
         <strong>⏳ Formula di calcolo non ancora configurata</strong>
         <span>I dati inseriti sono stati raccolti correttamente. Il preventivo automatico sarà disponibile non appena la formula di calcolo verrà fornita.</span>
       </div>`;

  resultBody.innerHTML = `
    <div class="result-summary">${summaryHTML}</div>
    ${priceHTML}
  `;
}
