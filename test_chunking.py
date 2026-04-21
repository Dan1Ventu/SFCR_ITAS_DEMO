import os
import docx
from docx2pdf import convert
from google.cloud import storage

# --- CONFIGURAZIONE ---
BUCKET_NAME = "data-platform-framework-genai" 
OUTPUT_GCS_FOLDER = "POC_Itas_SFCR/Output_Chunks_PDF/"
INPUT_WORD_FILE = "documento_test.docx" 

def upload_to_gcs(local_file_path, bucket_name, gcs_destination_path):
    """Carica un file locale su Google Cloud Storage."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(gcs_destination_path)
    blob.upload_from_filename(local_file_path)
    print(f"✅ Upload completato: gs://{bucket_name}/{gcs_destination_path}")

def split_and_convert_word(input_file):
    print(f"Avvio lettura del file: {input_file}")
    doc = docx.Document(input_file)
    
    chunks = []
    current_chunk_doc = docx.Document()
    chunk_index = 1
    chunk_title = "Capitolo_Intro" # Nome di default se c'è testo prima del primo titolo
    
    # 1. LOGICA DI CHUNKING
    for para in doc.paragraphs:
        # Controlliamo se il paragrafo è un Titolo Principale (Heading 1)
        # Se usi Word in italiano potrebbe chiamarsi 'Titolo 1', in inglese 'Heading 1'
        if para.style.name.startswith('Heading 1') or para.style.name.startswith('Titolo 1'):
            
            # Se il documento corrente ha già dei paragrafi, salvalo prima di iniziarne uno nuovo
            if len(current_chunk_doc.paragraphs) > 0:
                chunks.append((chunk_title, current_chunk_doc))
            
            # Inizia un nuovo documento per il nuovo capitolo
            current_chunk_doc = docx.Document()
            
            # Pulisce il titolo per usarlo come nome del file (rimuove spazi e caratteri strani)
            chunk_title = para.text.strip().replace(" ", "_").replace("/", "-")
            if not chunk_title:
                chunk_title = f"Capitolo_{chunk_index}"
            
            chunk_index += 1

        # Aggiungi il testo al documento frammento corrente
        # NOTA: In questo test base stiamo copiando solo il testo. 
        # La copia complessa di tabelle/immagini con python-docx richiede codice avanzato.
        if para.text.strip():
            current_chunk_doc.add_paragraph(para.text, style=para.style)

    # Aggiungi l'ultimo chunk residuo
    if len(current_chunk_doc.paragraphs) > 0:
        chunks.append((chunk_title, current_chunk_doc))

    print(f"Trovati {len(chunks)} capitoli. Inizio conversione e upload...")

    # 2. SALVATAGGIO, CONVERSIONE E UPLOAD
    for index, (title, chunk_doc) in enumerate(chunks):
        # Nomi file temporanei
        temp_docx = f"temp_{title}.docx"
        temp_pdf = f"temp_{title}.pdf"
        
        # Salva il pezzetto in Word
        chunk_doc.save(temp_docx)
        print(f"  -> Creato Word temporaneo: {temp_docx}")
        
        # Converte il pezzetto in PDF
        # docx2pdf aprirà Word in background per fare la conversione
        convert(temp_docx, temp_pdf)
        print(f"  -> Convertito in PDF: {temp_pdf}")
        
        # Carica su GCS
        gcs_path = f"{OUTPUT_GCS_FOLDER}{title}.pdf"
        upload_to_gcs(temp_pdf, BUCKET_NAME, gcs_path)
        
        # Pulizia dei file locali temporanei
        os.remove(temp_docx)
        os.remove(temp_pdf)

    print("\n🎉 Test completato con successo!")

if __name__ == "__main__":
    split_and_convert_word(INPUT_WORD_FILE)