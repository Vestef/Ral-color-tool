# Ral-color-tool — Slicer STL per fresatura a strati su CNC 3 assi

Strumento per **fresare un modello 3D (STL) con una CNC a 3 assi** usando la
tecnica dello *slab / layered milling*:

1. il modello viene **affettato** in fette orizzontali spesse quanto la lastra
   di materiale (es. **8 cm**);
2. ogni fetta viene fresata singolarmente sulla CNC (superficie 3D dall'alto);
3. le fette vengono poi **impilate e incollate** a ricostruire il pezzo.

Lo strumento estrae per ogni fetta la **sagoma reale** (tiene conto degli
sporti) ed esegue il **nesting** dei pezzi sulla **lastra di lavorazione**
(es. **200×120 cm**), minimizzando il numero di lastre.

## Perché lo slicing

Una CNC a 3 assi frese solo "dall'alto": non può lavorare i sottosquadri né
fianchi verticali profondi. Tagliando il modello in fette dello spessore del
materiale, ogni fetta diventa una superficie lavorabile dall'alto. Lo spessore
della fetta = spessore della lastra di materiale che userai (8 cm nel tuo caso).

## Installazione

```bash
pip install -r requirements.txt
```

## Uso

```bash
python -m stl_slicer modello.stl \
    --slice-height 80 \
    --sheet 2000 1200 \
    --spacing 10 \
    --margin 10 \
    --out output
```

> **Unità.** Lo STL è adimensionale: i valori sono nelle unità del modello,
> di norma **millimetri**. Quindi *fette da 8 cm → `--slice-height 80`* e
> *lastra 200×120 cm → `--sheet 2000 1200`*. Se il tuo STL è in pollici usa
> `--scale 25.4`; se è già in cm usa `--scale 10` per portarlo in mm
> (oppure passa i valori in cm: `--slice-height 8 --sheet 200 120`).

### Opzioni principali

| Opzione | Default | Descrizione |
|---|---|---|
| `--slice-height` | `80` | Spessore di ogni fetta (= spessore lastra materiale) |
| `--sheet W H` | `2000 1200` | Dimensioni della lastra di lavorazione |
| `--axis` | `z` | Asse di affettamento (`x`/`y`/`z`) |
| `--scale` | `1.0` | Fattore di scala sul modello |
| `--spacing` | `10` | Distanza minima tra i pezzi (kerf + sicurezza) |
| `--margin` | `10` | Bordo non utilizzabile della lastra |
| `--no-rotation` | off | Vieta la rotazione a 90° dei pezzi nel nesting |
| `--simplify` | `0.5` | Tolleranza di semplificazione della sagoma |
| `--no-stl` | off | Non esportare gli STL delle singole fette |
| `--out` | `output` | Cartella di output |

## Output

Nella cartella `--out`:

- `fette/fetta_NN.stl` — geometria 3D di ogni fetta, **pronta per il CAM**:
  importa la fetta nel tuo software CAM e genera il percorso utensile di
  finitura 3D dall'alto.
- `layout.png` — disposizione dei pezzi sulle lastre, con percentuale di
  riempimento. Il tratteggio è il blank rettangolare di materiale da tagliare,
  il blu è la sagoma reale del pezzo.
- `layout.json` — dati completi del nesting (posizione `x,y`, rotazione,
  quota `z_bottom/z_top` di ogni fetta).
- `report.csv` — stesse informazioni in tabella, per il foglio di taglio.

## Flusso di lavoro consigliato

1. Esegui lo slicer → ottieni le fette e il layout.
2. Taglia dalle lastre i **blank** rettangolari secondo `report.csv`
   (le coordinate `x,y,w,h` sono nel sistema della lastra).
3. Per ogni blank, importa `fette/fetta_NN.stl` nel CAM e frese la superficie
   3D dall'alto (sgrossatura + finitura).
4. Impila le fette in ordine di `z_bottom` crescente, allinea e incolla.

> Suggerimento: per l'allineamento in fase di incollaggio, aggiungi nel CAD
> dei fori-pin passanti comuni a tutte le fette, oppure usa riferimenti
> esterni alla sagoma.

## Note tecniche

- La **sagoma** di ogni fetta è la silhouette XY di *tutta* la geometria
  compresa nella fetta (unione dei triangoli proiettati): gli sporti che
  escono dal profilo inferiore sono quindi inclusi nel blank.
- Il **nesting** tratta ogni pezzo come rettangolo (il blank da tagliare):
  algoritmo MaxRects (Best Short Side Fit) con rotazione a 90° e spaziatura.
  È l'approccio standard per il taglio lastre: robusto e prevedibile. Un
  nesting a sagoma libera (poligonale) ridurrebbe ulteriormente gli sfridi
  ma è molto più complesso: possibile estensione futura.
- Se una fetta eccede la lastra, lo strumento lo segnala: riduci lo spessore,
  affetta su un altro asse, o suddividi il pezzo nel CAD.

## Esempio

Genera un modello di prova ed eseguilo:

```bash
python examples/make_sample.py
python -m stl_slicer examples/sample.stl --out output
```
