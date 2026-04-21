import io
import re
import docx
import pandas as pd
import pandas_gbq
from google.cloud import storage

def get_files_in_folder(bucket_name, folder_prefix):
    """Recupera la lista di tutti i file .pdf in una cartella GCS."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name) 
    blobs = bucket.list_blobs(prefix=folder_prefix)
    # return [blob for blob in blobs if blob.name.endswith('.docx')] versione V0
    return [blob for blob in blobs if blob.name.endswith('.pdf')]

# utilizzata solo nella versione V0
def extract_text_from_docx(blob):
    """Scarica e estrae il testo da un file Word su GCS."""
    content = blob.download_as_bytes() 
    doc = docx.Document(io.BytesIO(content)) 
    return "\n".join([para.text for para in doc.paragraphs]) 

def clean_text(text):
    """Pulisce il testo da artefatti Markdown e caratteri speciali.""" 
    text = re.sub(r'```json|```', '', text)
    text = text.replace('**', '').replace('*', '')
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\xff]', '', text) 
    return text.strip()

def save_excel_to_gcs(df, bucket_name, output_path):
    """Salva il DataFrame finale come file Excel su GCS."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    output_blob = bucket.blob(output_path)
    
    output_buffer = io.BytesIO()
    with pd.ExcelWriter(output_buffer, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Audit Compliance')
    
    output_blob.upload_from_string(output_buffer.getvalue(), 
                                   content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def gcs_excel_to_df(bucket_name, file_name):
    """
    Legge un file Excel da un bucket GCS e lo carica in un DataFrame pandas.
    """
    gcs_path = f'gs://{bucket_name}/{file_name}'
    
    try:
        df = pd.read_excel(gcs_path)
        print(f"File {file_name} caricato con successo dal bucket {bucket_name}.")
        return df
    except Exception as e:
        print(f"Errore durante il caricamento del file: {e}")
        return None

def get_rules_text(df, paragraph_code):
    """
    Cerca nel database delle regole il codice paragrafo 
    e restituisce una stringa formattata.
    """
    # Filtro: cerchiamo nella prima colonna (indice 0)
    relevant_rules = df[df.iloc[:, 0] == paragraph_code]
    
    if relevant_rules.empty:
        return f"Nessuna regola trovata per il paragrafo: {paragraph_code}"
    
    blocks = []
    for _, row in relevant_rules.iterrows():
        # Estrazione dati per posizione (colonne 3, 4, 5 -> indici 2, 3, 4)
        normativa = row.iloc[2]
        articolo = row.iloc[3]
        contenuto = row.iloc[4]
        
        # Formattazione del singolo blocco
        block = (
            f"Normativa: {normativa}\n"
            f"Articolo: {articolo}\n"
            f"Controllo:\n{contenuto}"
        )
        blocks.append(block)
    
    # Uniamo i blocchi con un separatore visivo se ce n'è più di uno
    return "\n\n---\n\n".join(blocks)

import pandas as pd

def save_df_to_bigquery(df, project_id, dataset_id, table_id):
    """
    Salva un DataFrame in una tabella BigQuery. 
    Se la tabella non esiste, la crea. 
    Se esiste, la svuota e inserisce i nuovi dati (overwrite).
    """
    
    # Costruiamo il path completo della tabella: dataset_id.table_id
    destination_table = f"{dataset_id}.{table_id}"
    
    try:
        pandas_gbq.to_gbq(
            df, # Il dataframe ora viene passato come primo argomento
            destination_table=destination_table,
            project_id=project_id,
            if_exists='replace',
            progress_bar=False # Comodo per non intasare i log durante la pipeline
        )
        print(f"Successo: La tabella {destination_table} è stata aggiornata.")
        
    except Exception as e:
        print(f"Errore durante il caricamento su BigQuery: {e}")
