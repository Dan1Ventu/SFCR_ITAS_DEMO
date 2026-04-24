import streamlit as st
import io
import os
import pandas as pd
from google.cloud import storage
from dotenv import load_dotenv
# from main_self_correction_callback import run_batch_compliance_audit
from main_self_correction_callback_v2 import run_batch_compliance_audit

# Carica le variabili d'ambiente per il bucket GCS
load_dotenv()
BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
INPUT_FOLDER = os.getenv("GCS_INPUT_FOLDER")

# Funzione di utility per convertire il DataFrame in Excel scaricabile in memoria
def to_excel(df):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Audit Results')
    processed_data = output.getvalue()
    return processed_data

# Imposta il titolo della pagina, l'intestazione e il LAYOUT WIDE
st.set_page_config(page_title="SFCR Compliance Audit", page_icon="📋", layout="wide")
st.title("Audit di Conformità SFCR")

# --- SEZIONE 1: UPLOAD ---
st.markdown("### 1. Caricamento Nuovi Documenti")
st.write("Seleziona un documento PDF e caricalo nel Cloud per includerlo nella prossima elaborazione.")

uploaded_file = st.file_uploader("Scegli un file PDF", type=["pdf"])

# Mostra il bottone di upload solo se è stato selezionato un file
if uploaded_file is not None:
    if st.button("Carica file su Cloud", icon="☁️"):
        try:
            with st.spinner(f"Caricamento del file {uploaded_file.name} su GCS in corso..."):
                storage_client = storage.Client()
                bucket = storage_client.bucket(BUCKET_NAME)
                
                # Il path di destinazione (es. POC_Itas_SFCR/Input_File_PDF/nomefile.pdf)
                blob = bucket.blob(INPUT_FOLDER + uploaded_file.name)
                
                # upload_from_file accetta direttamente l'oggetto file di Streamlit
                blob.upload_from_file(uploaded_file)
            st.success(f"✅ File `{uploaded_file.name}` caricato con successo nel bucket e pronto per l'analisi.")
        except Exception as e:
            st.error(f"Errore durante il caricamento su GCS: {e}")

st.divider()

# --- SEZIONE 2: AUDIT BATCH ---
st.markdown("### 2. Avvio Elaborazione")
st.write("Avvia l'audit reale su **tutti** i documenti salvati nel bucket e visualizza il report di conformità.")

if st.button("Avvia Compliance Audit", type="primary", icon="🚀"):
    
    # Contenitore per il testo di stato che si aggiornerà dinamicamente
    status_text = st.empty()
    
    # Definiamo la funzione di callback che il backend chiamerà per aggiornare la UI
    def update_ui(messaggio):
        status_text.info(messaggio)
        
    try:
        # Richiama la funzione di audit passando il nostro callback
        df_risultati = run_batch_compliance_audit(progress_callback=update_ui)
        
        if df_risultati is not None:
            # Svuota il contenitore di caricamento e mostra il successo
            status_text.empty() 
            st.success("🎉 Processo completato con successo!")
            
            # Bottone di Download Excel
            excel_file = to_excel(df_risultati)
            st.download_button(
                label="📥 Scarica Risultati in Excel",
                data=excel_file,
                file_name="Audit_Globale_SFCR.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            
            st.markdown("### Anteprima Risultati")
            
            # Visualizza il DataFrame direttamente in interfaccia con le dimensioni ampie
            st.dataframe(
                df_risultati,
                width=1600, 
                height=300,
                hide_index=True
            )
            
        else:
            status_text.empty()
            st.warning("L'audit è terminato ma non ha generato risultati da scaricare.")
            
    except Exception as e:
        status_text.empty()
        st.error(f"Si è verificato un errore durante l'esecuzione dell'audit: {e}")
