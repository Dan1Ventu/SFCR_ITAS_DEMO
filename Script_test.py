import os
import pandas as pd
from google.cloud import storage
from utils import get_files_in_folder, extract_text_from_docx, clean_text, gcs_excel_to_df, get_rules_text

BUCKET_NAME = "data-platform-framework-genai" 
INPUT_FOLDER = "POC_Itas_SFCR/Input_File_WORD/" 
EXCEL_RULES_PATH = "POC_Itas_SFCR/Input_Excel_Normativa/Regole Test.xlsx" 

def test_pipeline():
    print("=== INIZIO TEST FUNZIONI CF ===\n")

    # 1. Test gcs_excel_to_df
    print("--- Test 1: Caricamento Excel Regole ---")
    df_rules = gcs_excel_to_df(BUCKET_NAME, EXCEL_RULES_PATH) 
    if df_rules is not None:
        print(f"Successo! Caricate {len(df_rules)} righe di regole. \n")
    else:
        print("Errore nel caricamento dell'Excel. Verifica i permessi GCS. \n")
        return

    print(df_rules.head())

    # 2. Test get_files_in_folder
    print("--- Test 2: Recupero lista file Word ---")
    word_blobs = get_files_in_folder(BUCKET_NAME, INPUT_FOLDER) 
    print(f"Trovati {len(word_blobs)} file .docx nella cartella.\n")

    if word_blobs:
        # Prendi il primo file per i test successivi
        sample_blob = word_blobs[0]
        
        # 3. Test extract_text_from_docx
        print(f"--- Test 3: Estrazione testo da {sample_blob.name} ---")
        raw_text = extract_text_from_docx(sample_blob) 
        print(f"Testo estratto (primi 100 caratteri): {raw_text[:100]}... \n")

        # 4. Test clean_text
        print("--- Test 4: Pulizia del testo ---")
        cleaned = clean_text(raw_text) 
        print("Testo pulito con successo (rimossi artefatti Markdown). \n")

    file_name = os.path.basename(word_blobs[0].name)
    test_code = file_name.split(' ')[0] if ' ' in file_name else "N/A"

    # 5. Test get_rules_text
    print("--- Test 5: Ricerca regola per Paragrafo ---")
    
    if not df_rules.empty:
        print(f"Ricerca regole per codice: {test_code}")
        rules_output = get_rules_text(df_rules, test_code) 
        print(f"Risultato:\n{rules_output}\n") 

    print("=== TEST COMPLETATI ===")

if __name__ == "__main__":
    test_pipeline()