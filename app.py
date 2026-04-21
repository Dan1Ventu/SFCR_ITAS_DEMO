import streamlit as st
import io
import pandas as pd
# from main_self_correction import run_batch_compliance_audit  --> no update su streamlit ma funziona
from main_self_correction_callback import run_batch_compliance_audit

# Funzione di utility per convertire il DataFrame in Excel scaricabile in memoria
def to_excel(df):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Audit Results')
    processed_data = output.getvalue()
    return processed_data

# Imposta il titolo della pagina e l'intestazione
st.set_page_config(page_title="SFCR Compliance Audit", page_icon="📋")
st.title("Audit di Conformità SFCR")

# --- SEZIONE "TO BE" (Solo Estetica / Mock-up) ---
st.markdown("### 1. Analisi Singolo Documento (Demo \"TO BE\")")
st.write("Carica manualmente il documento Word o PDF da questa interfaccia.")

uploaded_file = st.file_uploader("Scegli un file Word o PDF", type=["docx", "pdf"])

if uploaded_file is not None:
    # Mostra il messaggio puramente estetico
    st.info(f"📄 File `{uploaded_file.name}` caricato visivamente.")
    st.warning("⚠️ **Attenzione:** Non ancora abilitato. Demo visiva dell'interfaccia futura.")
    
    # Un bottone finto disabilitato per rendere l'idea
    st.button("Avvia Analisi sul file caricato", disabled=True)

st.divider()

# --- SEZIONE PROCESSO REALE (Batch GCS) ---
st.markdown("### 2. Elaborazione Batch (Funzionante)")
st.write("Avvia l'audit reale sui documenti PDF già salvati in precedenza e scarica il report.")

# Crea il bottone per lanciare il processo vero e proprio
if st.button("Avvia Compliance Audit", type="primary"):
    
    # 1. Creiamo un contenitore vuoto per il testo di stato che si aggiornerà
    status_text = st.empty()
    
    # 2. Definiamo la funzione di callback che il backend chiamerà
    def update_ui(messaggio):
        # Sovrascrive il testo nel contenitore con il nuovo messaggio
        status_text.info(messaggio)
        
    try:
        # 3. Richiama la funzione passando il nostro callback
        df_risultati = run_batch_compliance_audit(progress_callback=update_ui)
        
        if df_risultati is not None:
            # Svuota il contenitore di caricamento e mostra il successo
            status_text.empty() 
            st.success("🎉 Processo completato con successo! I risultati sono salvati su BigQuery e GCS.")
            
            excel_file = to_excel(df_risultati)
            
            st.download_button(
                label="📥 Scarica Risultati in Excel",
                data=excel_file,
                file_name="Audit_Globale_SFCR.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            status_text.empty()
            st.warning("L'audit è terminato ma non ha generato risultati da scaricare.")
            
    except Exception as e:
        status_text.empty()
        st.error(f"Si è verificato un errore durante l'esecuzione dell'audit: {e}")

