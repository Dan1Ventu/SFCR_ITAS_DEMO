import os
import json
import pandas as pd
from datetime import datetime
from google import genai
from google.genai.types import HttpOptions, GenerateContentConfig, Part
from dotenv import load_dotenv
from utils import (get_files_in_folder, clean_text, save_excel_to_gcs, 
                   gcs_excel_to_df, get_rules_text, save_df_to_bigquery)

load_dotenv() 

# Configurazione environment
PROJECT_ID = os.getenv("GCP_PROJECT_ID") 
LOCATION = os.getenv("GCP_LOCATION") 
GOOGLE_GENAI_USE_VERTEXAI = os.getenv("GOOGLE_GENAI_USE_VERTEXAI")
BUCKET_NAME = os.getenv("GCS_BUCKET_NAME") 
INPUT_FOLDER = os.getenv("GCS_INPUT_FOLDER") # "POC_Itas_SFCR/Input_File_PDF/"
INPUT_RULES = os.getenv("GCS_INPUT_EXCEL_RULE") #POC_Itas_SFCR/Input_Excel_Normativa/Regole Test.xlsx 
OUTPUT_EXCEL_PATH = os.getenv("GCS_OUTPUT_EXCEL") # "POC_Itas_SFCR/Output_Check_Conformita/Audit_Globale_SFCR.xlsx"
MODEL_NAME = os.getenv("GEMINI_MODEL") 
DATASET_ID = os.getenv("BIGQUERY_DATASET_ID") #POC_ITAS_SFCR
TABLE_ID = os.getenv("BIGQUERY_TABLE_ID") #OUTPUT_CHECK_CONFORMITA

def run_batch_compliance_audit(progress_callback=None):
    def log_update(message):
        print(message)
        if progress_callback:
            progress_callback(message)

    log_update("🚀 Avvio Compliance Audit...")

    # Inizializzazione Client Unificato
    client = genai.Client(
        vertexai=GOOGLE_GENAI_USE_VERTEXAI,
        project=PROJECT_ID, 
        location=LOCATION,
        http_options=HttpOptions(api_version="v1")
    )

    all_results = []
    all_results_bq = []

    # 1. Recupero file
    files = get_files_in_folder(BUCKET_NAME, INPUT_FOLDER)
    totale_file = len(files)
    log_update(f"📂 Trovati {totale_file} file da elaborare nel bucket.")

    # Definisci lo schema per forzare le colonne dell'Excel
    expected_schema = {
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {
                "riferimento_normativo": {"type": "STRING"},
                "conformita": {"type": "STRING"}, # Es: 'Conforme', 'Incompleto', 'Mancante'
                "spiegazione": {"type": "STRING"},
            },
            "required": ["riferimento_normativo", "conformita", "spiegazione"]
        }
    }

    # Leggo le regole
    rules_df = gcs_excel_to_df(BUCKET_NAME, INPUT_RULES)

    for index, blob in enumerate(files, start=1):
        file_name = os.path.basename(blob.name)
        paragraph_code = file_name.split(' ')[0] if ' ' in file_name else "N/A"
        
        log_update(f"⏳ [{index}/{totale_file}] Inizio analisi capitolo: {paragraph_code} ({file_name})")
        # full_text = extract_text_from_docx(blob) Versione vecchia in cui leggevo solo il testo
        gcs_uri = f"gs://{BUCKET_NAME}/{blob.name}"
        
        # Creazione parte PDF corretta per l'SDK genai
        pdf_part = Part.from_uri(
            file_uri=gcs_uri,
            mime_type="application/pdf"
        )
        rules_text = get_rules_text(rules_df, paragraph_code)

        # --- STEP 1: ANALISI ---
        prompt_audit = f"""***Ruolo: Senior Compliance Officer esperto in normativa IVASS e regolamentazione assicurativa italiana. Esperto in Legal Prompt Engineering e analisi tecnica di testi regolamentari.

***Obiettivo: Eseguire un audit tecnico di conformità "Zero-Tolerance". Devi mappare ogni singola unità informativa richiesta (Excel) rispetto al contenuto del documento Word fornito in allegato, analizzando testi, tabelle e immagini presenti.
***Protocollo di Analisi (Seguire rigorosamente):
Per ogni riga presente nelle "Informazioni Obbligatorie", segui questi tre passaggi logici prima di generare l'output:
- Identificazione: Trova nel testo l'esatto segmento che tratta l'informazione richiesta.
- Validazione Semantica: Se il testo è presente ma usa sinonimi, conferma che l'obbligo giuridico sia preservato.
- Check di Integrità: Verifica se l'informazione è "Atomica". Se un requisito richiede due elementi (es. "Termine di preavviso" E "Modalità di invio") e ne manca uno, il requisito deve essere classificato come NON CONFORME.

***Limitazioni Rigide:
- No Allucinazioni: Se un requisito non è esplicitamente presente o chiaramente deducibile per sinonimia legale, consideralo mancante.
- No Soggettività: Non valutare la "chiarezza" o lo "stile". Valuta solo la presenza e l'esattezza normativa.
- Consistenza: Tratta ogni check come un test booleano (Sì/No).
- Se hai anche solo il minimo dubbio che un check non sia soddisfatto perchè incompleto o mancante segnalalo come 'NON CONFORME'.
- Se il requisito non risulta applicabile segnalalo come 'NON CONFORME'.

*** Input Dati:
File Word in allegato.
        
Informazioni Obbligatorie da verificare:

INFORMAZIONI: {rules_text}

*** Formato di Output (Rigoroso):
Genera ESCLUSIVAMENTE un array JSON. Non aggiungere commenti prima o dopo il codice. Ogni oggetto dell'array deve mappare uno specifico requisito normativo testato.

Struttura dell'oggetto JSON:
- riferimento_normativo: (string) La norma esatta (es. "Art. 293 co. 1 lett. a").
- conformita: (string) Valori ammessi: "CONFORME", "NON CONFORME".
- spiegazione: (string) Spiegazione nel dettaglio della conformità o dettaglio della lacuna

Esempio di output atteso in caso di mancanza:
[
{{
"riferimento_normativo": "Art. 293 co. 1 lett. c",
"conformita": "NON CONFORME",
"spiegazione": "Il testo non riporta il nome e gli estremi del revisore esterno."
}}
]

Se tutti i punti sono conformi, restituisci un array con un singolo oggetto dove riferimento_normativo è "GENERALE" e stato è "CONFORME".
"""
        # Chiamata al modello
        response1 = client.models.generate_content(
            model=MODEL_NAME,
            contents=[pdf_part, prompt_audit],
            config=GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=expected_schema
            )
        )

        first_draft_audit = response1.text
        log_update(f"   ✓ Step 1 completato. Avvio Revisione per {paragraph_code}...")

        # --- STEP 2: REVISIONE ---
        prompt_senior_review = f"""***Ruolo: Senior Compliance Officer & Quality Auditor.
Il tuo compito è revisionare, correggere e validare l'audit di conformità eseguito da un assistente junior.

***Dati per la revisione:
1. DOCUMENTO ORIGINALE: (Vedi file PDF allegato)
2. REGOLE DA RISPETTARE: {rules_text}
3. BOZZA AUDIT DA VALIDARE: 
{first_draft_audit}

***Tuo Obiettivo:
Analizza la "Bozza Audit" confrontandola con il PDF e le "Regole".
- Se l'assistente ha mancato una tabella o un'immagine nel PDF che soddisfa un requisito, correggi lo stato in "CONFORME".
- Se l'assistente è stato troppo generico, rendi la "spiegazione" più tecnica e dettagliata.
- Identifica eventuali allucinazioni (riferimenti normativi non presenti nel PDF).
- Se hai anche solo il minimo dubbio che un check non sia soddisfatto perchè incompleto o mancante segnalalo come 'NON CONFORME'.
- Se il requisito non risulta applicabile segnalalo come 'NON CONFORME'.
- Mantieni lo stesso schema JSON.

*** Formato di Output (Rigoroso):
Genera ESCLUSIVAMENTE un array JSON. Non aggiungere commenti prima o dopo il codice. Ogni oggetto dell'array deve mappare uno specifico requisito normativo testato.

Struttura dell'oggetto JSON:
- riferimento_normativo: (string) La norma esatta (es. "Art. 293 co. 1 lett. a").
- conformita: (string) Valori ammessi: "CONFORME", "NON CONFORME".
- spiegazione: (string) Spiegazione nel dettaglio della conformità o dettaglio della lacuna

Esempio di output atteso in caso di mancanza:
[
{{
"riferimento_normativo": "Art. 293 co. 1 lett. c",
"conformita": "NON CONFORME",
"spiegazione": "Il testo non riporta il nome e gli estremi del revisore esterno."
}}
]

Se tutti i punti sono conformi, restituisci un array con un singolo oggetto dove riferimento_normativo è "GENERALE" e stato è "CONFORME".
"""

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[pdf_part, prompt_senior_review],
            config=GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=expected_schema
            )
        )

        log_update(f"   ✓ Revisione terminata per {paragraph_code}.")

        try:
            # Pulizia testo per sicurezza (a volte il modello mette ```json ... ```)
            clean_json = response.text.replace("```json", "").replace("```", "").strip()
            analysis_data = json.loads(clean_json)
            
            for item in analysis_data:
                all_results.append({
                    "Codice_paragrafo_input": paragraph_code,
                    "Nome_file": file_name,
                    "Riferimento_Normativo": item.get("riferimento_normativo"),
                    "Conformita_file": item.get("conformita"),
                    "Spiegazione": clean_text(item.get("spiegazione"))
                })

                all_results_bq.append({
                    "CODICE_PARAGRAFO_INPUT": paragraph_code,
                    "NOME_FILE": file_name,
                    "RIFERIMENTO_NORMATIVO": item.get("riferimento_normativo"),
                    "CONFORMITA_FILE": item.get("conformita"),
                    "SPIEGAZIONE": clean_text(item.get("spiegazione")),
                    "MODELLO": MODEL_NAME,
                    "PROMPT_ANALISTA": prompt_audit,
                    "PROMPT_REVISORE": prompt_senior_review,
                    "FIRST_DRAFT_AUDIT": first_draft_audit
                })
        except Exception as e:
            log_update(f"   ❌ Errore nel parsing del file {file_name}: {e}")

    # 3. Salvataggio finale
    if all_results:
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        df = pd.DataFrame(all_results)
        df_to_bq = pd.DataFrame(all_results_bq)
        df_to_bq.insert(0, 'TIMESTAMP_CARICAMENTO', current_time)
        save_df_to_bigquery(df_to_bq.astype(str), PROJECT_ID, DATASET_ID, TABLE_ID)
        save_excel_to_gcs(df, BUCKET_NAME, OUTPUT_EXCEL_PATH)
        log_update(f"✅ Processo completato.")
        return df
    
    return None

if __name__ == "__main__":
    run_batch_compliance_audit()