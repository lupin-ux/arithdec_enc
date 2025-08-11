import sys
import time
import struct
import os
from collections import Counter

# Constantes pour l'arithmétique sur 32 bits
BITS = 32
MAX = (1 << BITS) - 1
TOP_BIT = 1 << (BITS - 1)
SECOND_BIT = 1 << (BITS - 2)

def build_cum_freq(freqs):
    cum = 0
    cum_freq = {}
    symbols = sorted(freqs.keys())
    for symbol in symbols:
        cum_freq[symbol] = cum
        cum += freqs[symbol]
    return cum_freq, cum

def encode_file(input_path, output_path):
    start_time = time.time()
    
    with open(input_path, "rb") as f:
        data = f.read()
    orig_size = len(data)
    
    freqs = Counter(data)
    total_freq = orig_size
    cum_freq, _ = build_cum_freq(freqs)
    
    low = 0
    high = MAX
    underflow_bits = 0
    bit_buffer = bytearray()
    current_byte = 0
    bit_count = 0

    for byte in data:
        byte = int(byte)
        total_range = high - low + 1
        symbol_low = cum_freq[byte]
        symbol_high = symbol_low + freqs[byte]
        
        high = low + (total_range * symbol_high) // total_freq - 1
        low = low + (total_range * symbol_low) // total_freq
        
        while True:
            if high < TOP_BIT:
                bit_val = 0
                underflow_val = 1
            elif low >= TOP_BIT:
                bit_val = 1
                underflow_val = 0
                low -= TOP_BIT
                high -= TOP_BIT
            elif low >= SECOND_BIT and high < 3 * SECOND_BIT:
                underflow_bits += 1
                low -= SECOND_BIT
                high -= SECOND_BIT
                low <<= 1
                high = (high << 1) | 1
                continue
            else:
                break

            # Écrire le bit principal
            current_byte = (current_byte << 1) | bit_val
            bit_count += 1
            if bit_count == 8:
                bit_buffer.append(current_byte)
                current_byte = 0
                bit_count = 0

            # Écrire les bits d'underflow
            for _ in range(underflow_bits):
                current_byte = (current_byte << 1) | underflow_val
                bit_count += 1
                if bit_count == 8:
                    bit_buffer.append(current_byte)
                    current_byte = 0
                    bit_count = 0

            underflow_bits = 0
            low <<= 1
            high = (high << 1) | 1
    
    underflow_bits += 1
    if low < SECOND_BIT:
        bit_val = 0
        underflow_val = 1
    else:
        bit_val = 1
        underflow_val = 0

    # Écrire le bit final
    current_byte = (current_byte << 1) | bit_val
    bit_count += 1
    if bit_count == 8:
        bit_buffer.append(current_byte)
        current_byte = 0
        bit_count = 0

    # Écrire les bits d'underflow restants
    for _ in range(underflow_bits):
        current_byte = (current_byte << 1) | underflow_val
        bit_count += 1
        if bit_count == 8:
            bit_buffer.append(current_byte)
            current_byte = 0
            bit_count = 0

    # Écrire le dernier byte partiel
    if bit_count > 0:
        current_byte <<= (8 - bit_count)
        bit_buffer.append(current_byte)
    
    comp_size = len(bit_buffer) + 5 * len(freqs) + 5
    comp_ratio = comp_size / orig_size if orig_size > 0 else 0
    
    with open(output_path, "wb") as f:
        # Écrire l'en-tête
        f.write(struct.pack(">I", orig_size))
        f.write(bytes([len(freqs)]))
        for byte, count in freqs.items():
            f.write(bytes([byte]))
            f.write(struct.pack(">I", count))
        
        # Écrire les données compressées
        f.write(bytes(bit_buffer))
    
    elapsed = time.time() - start_time
    print(f"Taille originale: {orig_size} octets")
    print(f"Taille compressée: {comp_size} octets")
    print(f"Taux de compression: {comp_ratio:.2%}")
    print(f"Temps d'encodage: {elapsed:.4f} secondes")

def decode_file(input_path, output_path):
    start_time = time.time()
    
    # Vérifier que le fichier d'entrée existe
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Fichier d'entrée introuvable: {input_path}")
    
    with open(input_path, "rb") as f:
        # Vérifier que le fichier a une taille suffisante
        if os.path.getsize(input_path) < 5:
            raise ValueError("Fichier d'entrée trop court pour contenir l'en-tête")
            
        orig_size = struct.unpack(">I", f.read(4))[0]
        num_symbols = ord(f.read(1))
        
        freqs = {}
        for _ in range(num_symbols):
            symbol = ord(f.read(1))
            count = struct.unpack(">I", f.read(4))[0]
            freqs[symbol] = count
        
        cum_freq, total_freq = build_cum_freq(freqs)
        data = bytearray()
        low = 0
        high = MAX
        value = 0
        bit_buffer = f.read()
        total_bits = len(bit_buffer) * 8
        bit_index = 0
        
        # Fonction pour lire un bit (MSB first)
        def read_bit():
            nonlocal bit_index
            if bit_index >= total_bits:
                return 0
            byte_index = bit_index // 8
            bit_pos = 7 - (bit_index % 8)
            bit_index += 1
            return (bit_buffer[byte_index] >> bit_pos) & 1
        
        # Initialiser la valeur avec les premiers BITS bits
        for _ in range(BITS):
            value = (value << 1) | read_bit()
        
        for _ in range(orig_size):
            total_range = high - low + 1
            # Éviter la division par zéro
            if total_range == 0:
                raise ValueError("Intervalle nul dans le décodeur")
                
            # Calculer la valeur cumulative normalisée
            offset = value - low
            cum = (offset * total_freq) // total_range
            cum = min(cum, total_freq - 1)  # S'assurer que cum est dans la plage
            
            # Recherche binaire du symbole correspondant
            symbol = None
            symbols = sorted(cum_freq.keys())
            low_idx = 0
            high_idx = len(symbols) - 1
            
            while low_idx <= high_idx:
                mid = (low_idx + high_idx) // 2
                s = symbols[mid]
                start = cum_freq[s]
                end = start + freqs[s]
                
                if start <= cum < end:
                    symbol = s
                    break
                elif cum < start:
                    high_idx = mid - 1
                else:
                    low_idx = mid + 1
            
            if symbol is None:
                raise ValueError("Symbol not found")
            
            data.append(symbol)
            symbol_low = cum_freq[symbol]
            symbol_high = symbol_low + freqs[symbol]
            
            high = low + (total_range * symbol_high) // total_freq - 1
            low = low + (total_range * symbol_low) // total_freq
            
            while True:
                if high < TOP_BIT:
                    pass
                elif low >= TOP_BIT:
                    value -= TOP_BIT
                    low -= TOP_BIT
                    high -= TOP_BIT
                elif low >= SECOND_BIT and high < 3 * SECOND_BIT:
                    value -= SECOND_BIT
                    low -= SECOND_BIT
                    high -= SECOND_BIT
                else:
                    break
                
                low <<= 1
                high = (high << 1) | 1
                value = (value << 1) | read_bit()
    
    with open(output_path, "wb") as f:
        f.write(data)
    
    elapsed = time.time() - start_time
    print(f"Temps de décodage: {elapsed:.4f} secondes")

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage:")
        print("  Encoder: python arithDecoder.py encode input.txt output.bin")
        print("  Decoder: python arithDecoder.py decode input.bin output.txt")
        sys.exit(1)
    
    mode = sys.argv[1]
    input_file = sys.argv[2]
    output_file = sys.argv[3]
    
    if mode == "encode":
        encode_file(input_file, output_file)
    elif mode == "decode":
        decode_file(input_file, output_file)
    else:
        print("Mode invalide. Utiliser 'encode' ou 'decode'")
        sys.exit(1)
