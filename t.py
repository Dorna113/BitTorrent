import sys
import os
import hashlib
import random
import string
import socket
import asyncio
import time
import struct
from urllib.parse import urlencode
from urllib.request import urlopen

ANDAZEYE_BLOCK = 2**14 #اندازه یک بلوک
etelaat_torrent = {} 
shenase_hamta = b''
vaziat_piece_ha = []
dade_piece_ha = []#داده های دریافت شده برای هر قطعه
tedad_kol_piece_ha = 0
tedad_download_shode = 0
file_ha_baz = []
ghofl = asyncio.Lock()#قفل  برای جلوگیری از تداخل بین وظایف
 

 #رمزگشایی داده های bencode
def bdecode(data):
    def decode_it(data, index):
        if data[index:index+1] == b'i':   #عدد
            e_pos = data.find(b'e', index)
            num = int(data[index+1:e_pos])
            return num, e_pos + 1
        elif data[index:index+1] == b'l':   #لیست
            index += 1
            l = []
            while data[index:index+1] != b'e':
                val, index = decode_it(data, index)
                l.append(val)
            return l, index + 1
        elif data[index:index+1] == b'd': #دیکشنری
            index += 1
            d = {}
            while data[index:index+1] != b'e':
                key, index = decode_it(data, index)
                val, index = decode_it(data, index)
                d[key] = val
            return d, index + 1
        else:   #رشته
            colon_pos = data.find(b':', index)
            length = int(data[index:colon_pos])
            start = colon_pos + 1
            end = start + length
            return data[start:end], end
    try:
        result, _ = decode_it(data, 0)
        return result
    except Exception:
        raise ValueError("Invalid bencoded data")

# کد گزاری به bencode
def bencode(data):
    if isinstance(data, int):
        return b'i' + str(data).encode() + b'e'
    elif isinstance(data, bytes):
        return str(len(data)).encode() + b':' + data
    elif isinstance(data, list):
        return b'l' + b''.join([bencode(item) for item in data]) + b'e'
    elif isinstance(data, dict):
        encoded = b''
        for key, value in sorted(data.items()):
            encoded += bencode(key)
            encoded += bencode(value)
        return b'd' + encoded + b'e'
    else:
        raise TypeError("Unsupported type for bencoding")

#خواندن فایل تورنت و بیرون اوردن اطلاعات مهم ان.ادرس ترکر .اندازه فایل .هش قطعات
def khundan_file_torrent(filepath):
    global tedad_kol_piece_ha
    with open(filepath, 'rb') as f:
        content = f.read()
    meta_info = bdecode(content)
    info = meta_info[b'info'] # جدا کردن بخش اینفو فایل تورنت و اینفو هش.
    hash_info = hashlib.sha1(bencode(info)).digest()
    size_koli = 0
    file_ha = []
    #تورنت چند فایلی .اندازه و مسیر هر فایل رو جمع میکنه.
    if b'files' in info:
        for f in info[b'files']:
            size_koli += f[b'length']
            path_parts = [part.decode('utf-8') for part in f[b'path']]
            file_ha.append({'path': os.path.join(*path_parts), 'length': f[b'length']})
    else: #تورنت تک فایلی باشه .اندازه و نام فایل رو میگره.
        size_koli = info[b'length']
        file_ha.append({'path': info[b'name'].decode('utf-8'), 'length': size_koli})
    hash_haye_pieceha = []
    pieces_raw = info[b'pieces']
    for i in range(0, len(pieces_raw), 20):
        hash_haye_pieceha.append(pieces_raw[i:i+20]) # هش های قطعات هر قطعه 20 بایت رو جدا میکنه و تعداد کل قطعات رو ذخیره میکنه.
    tedad_kol_piece_ha = len(hash_haye_pieceha)
    #یه دیکشنری با اطلاعات ادرس سرور ترکر .اندازه هر قطعه.اندازه کل فایل ها.لیست فایل ها و مسیرشون .لیست هش های قطعات
    return {
        'info_hash': hash_info, 'announce': meta_info[b'announce'].decode('utf-8'),
        'piece_length': info[b'piece length'], 'total_size': size_koli,
        'files': file_ha, 'piece_hashes': hash_haye_pieceha
    }

#ارتباط با سرور ترکر تا لیستی از همتاها کاربرانی که فایل رو دارن بگیره.
def gereftan_hamtaha_az_tracker():
    #درخواست اح تی تی پی به ترکر با پارامتر هایی مثل شناسه تورنت .شناسه کلاینت . پورت پیش فرض بیت تورنت مقدار دانلود و اپلود
    param_ha = {
        'info_hash': etelaat_torrent['info_hash'], 'peer_id': shenase_hamta, 'port': 6881,
        'uploaded': 0, 'downloaded': 0, 'left': etelaat_torrent['total_size'],
        'compact': 1, 'event': 'started'
    }
    #ساخت ادرس درخواست: ادرس ترکر +پارامتر ها
    address = etelaat_torrent['announce'] + '?' + urlencode(param_ha)
    try:#ارسال درخواست به ترکر و گرفتن پاسخ
        pasokh = urlopen(address, timeout=15).read()
        etelaat_tracker = bdecode(pasokh)
        if b'peers' not in etelaat_tracker:#چک کردن لیست همتاها که در پاسخ به ترکر باشه.
            print(f"Tracker response error: {etelaat_tracker.get(b'failure reason', 'No peers found')}")
            return []
        #استخراج لیست همتاها
        hamtahaye_kham = etelaat_tracker[b'peers']
        hamtaha = [] #جدا کردن 6 بایت همتا
        for i in range(0, len(hamtahaye_kham), 6):
            ip = socket.inet_ntoa(hamtahaye_kham[i:i+4])
            port = struct.unpack('!H', hamtahaye_kham[i+4:i+6])[0]
            hamtaha.append((ip, port))
        return hamtaha
    except Exception as e:
        print(f"Tracker connection error: {e}")
        return []

#گرفتن قطعه بدی برای دانلود
async def piece_baadi_ro_begir():
    async with ghofl:
        for i in range(tedad_kol_piece_ha):
            if vaziat_piece_ha[i] == 0: #قطعه دانلود نشده
                vaziat_piece_ha[i] = 1 #قطعه دانلود شده
                return i
    return None

#بررسی و نوشتن قطعه : بررسی قطعه دانلود شده با مقایسه هش
#چک کردن اندازه قطعه.وصل کردن بلوک ها و مقاسه هش
async def check_kardan_va_neveshtan_piece(shomare_piece):
    global tedad_download_shode
    piece_size = etelaat_torrent['piece_length']
    if shomare_piece == tedad_kol_piece_ha - 1:
        last_piece_size = etelaat_torrent['total_size'] % etelaat_torrent['piece_length']
        if last_piece_size > 0:
            piece_size = last_piece_size
    if any(b is None for b in dade_piece_ha[shomare_piece][: (piece_size + ANDAZEYE_BLOCK - 1) // ANDAZEYE_BLOCK]):
        return False
    dade_piece = b''.join(dade_piece_ha[shomare_piece])
    dade_piece = dade_piece[:piece_size]
    hash_piece = hashlib.sha1(dade_piece).digest()
    if hash_piece == etelaat_torrent['piece_hashes'][shomare_piece]:
        async with ghofl:
            #اگر هش با هش اصلی از فایل تورنت مطابقت داشت 
            if vaziat_piece_ha[shomare_piece] == 2: return True 
            vaziat_piece_ha[shomare_piece] = 2
            tedad_download_shode += 1
            #نوشتن داده قطعه در فایل مقصد باتوجه به افست درست
        offset_piece = shomare_piece * etelaat_torrent['piece_length']
        makan_felee_dar_piece = 0
        while makan_felee_dar_piece < len(dade_piece):
            offset_file = 0
            for f_handle, f_info in zip(file_ha_baz, etelaat_torrent['files']):
                if offset_piece < offset_file + f_info['length']:
                    f_handle.seek(offset_piece - offset_file)
                    dade_baraye_neveshtan = dade_piece[makan_felee_dar_piece:]
                    meghdar_neveshtan = min(len(dade_baraye_neveshtan), f_info['length'] - (offset_piece - offset_file))
                    f_handle.write(dade_baraye_neveshtan[:meghdar_neveshtan])
                    makan_felee_dar_piece += meghdar_neveshtan
                    offset_piece += meghdar_neveshtan
                    if makan_felee_dar_piece >= len(dade_piece):
                        break
                offset_file += f_info['length']
        dade_piece_ha[shomare_piece] = []
        return True
    else: #اگر هش درست نبود.نامعتبر بودن داده 
        print(f"\nPiece {shomare_piece} FAILED hash check.")
        async with ghofl:
            vaziat_piece_ha[shomare_piece] = 0
        num_blocks = (etelaat_torrent['piece_length'] + ANDAZEYE_BLOCK - 1) // ANDAZEYE_BLOCK
        dade_piece_ha[shomare_piece] = [None] * num_blocks
        return False

#ارتباط با یک همتا و درخواست قطعات فایل و ذخیره داده های دریافتی
#با ادرس ای پی و پورت همتا وصل میشه و یه پیام دست دادن که شامل پروتکل هش تورنت و پیر ای دی
async def worker(ip, port):
    my_piece_index = None
    reader, writer = None, None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=10)
        reshte_protocol = b"BitTorrent protocol"
        dast_dadan = struct.pack('!B', len(reshte_protocol)) + reshte_protocol + (b'\x00' * 8) + etelaat_torrent['info_hash'] + shenase_hamta
        writer.write(dast_dadan)
        #چک کردن پاسخ دست دادن تا مطمن شه همتا درسته یا نه.
        await writer.drain()
        pasokh = await asyncio.wait_for(reader.read(len(dast_dadan)), timeout=10)
        if not pasokh or pasokh[28:48] != etelaat_torrent['info_hash']:
            return
        
        hamta_khafast = True
        am_requesting = False
        buffer = b''
        writer.write(struct.pack('!IB', 1, 2))  # پیام اینترستد میفرسته تا بگه میخواد داده بگیره
        await writer.drain()

        while tedad_download_shode < tedad_kol_piece_ha:
            data = await asyncio.wait_for(reader.read(65536), timeout=120)
            if not data:
                break
            
            buffer += data
            
            while len(buffer) >= 4:
                try:
                    msg_len = struct.unpack('!I', buffer[:4])[0]
                    if msg_len == 0:  
                        buffer = buffer[4:]
                        continue
                    
                    if len(buffer) < 4 + msg_len:
                        break  

                    shenase_payam = buffer[4]
                    payload = buffer[5:4 + msg_len]
                    buffer = buffer[4 + msg_len:]

                    #پردازش پیام های دریافتی از همتا
                    if shenase_payam == 0:  # همتا نمیتونه داده بفرسته
                        hamta_khafast = True
                        am_requesting = False
                    elif shenase_payam == 1:  # همتا اجازه میده داده درخواست کنیم
                        hamta_khafast = False
                    elif shenase_payam == 7:  # فرستادن یه بلوک از یک قطعه
                        shomare_piece_reside, offset_block = struct.unpack('!II', payload[:8])
                        dade_block = payload[8:]
                        shomare_block = offset_block // ANDAZEYE_BLOCK
                        # اگر قطعه کامل شد با تابع چک کردن و نوشتن قطعه بررسی و ذخیره میشه.
                        is_complete = False
                        async with ghofl:
                            if my_piece_index is not None and shomare_piece_reside == my_piece_index and vaziat_piece_ha[shomare_piece_reside] == 1:
                                dade_piece_ha[shomare_piece_reside][shomare_block] = dade_block
                        
                        if my_piece_index is not None and shomare_piece_reside == my_piece_index:
                            is_complete = await check_kardan_va_neveshtan_piece(shomare_piece_reside)
                        
                        if is_complete:
                            am_requesting = False
                            my_piece_index = None
                
                except struct.error:
                    buffer = b'' 
                    break

            #اگر خطایی رخ بده قطعه در حال دانلود ازاد میشه تا همتای دیگه بگیرتش
            if not hamta_khafast and not am_requesting:
                piece_to_get = await piece_baadi_ro_begir()
                if piece_to_get is not None:
                    my_piece_index = piece_to_get
                    am_requesting = True
                    
                    piece_size = etelaat_torrent['piece_length']
                    if my_piece_index == tedad_kol_piece_ha - 1:
                        last_piece_size = etelaat_torrent['total_size'] % etelaat_torrent['piece_length']
                        if last_piece_size > 0: piece_size = last_piece_size
                    
                    num_blocks = (piece_size + ANDAZEYE_BLOCK - 1) // ANDAZEYE_BLOCK
                    for i in range(num_blocks):
                        block_offset = i * ANDAZEYE_BLOCK
                        block_size = min(ANDAZEYE_BLOCK, piece_size - block_offset)
                        if block_size <= 0: continue
                        request_payload = struct.pack('!III', my_piece_index, block_offset, block_size)
                        writer.write(struct.pack('!IB', 13, 6) + request_payload)
                    await writer.drain()

    except (asyncio.TimeoutError, ConnectionResetError, BrokenPipeError, ConnectionAbortedError, struct.error):
        pass 
    except Exception:
        pass 
    finally:
        if my_piece_index is not None:
            async with ghofl:
                if vaziat_piece_ha[my_piece_index] == 1:
                    vaziat_piece_ha[my_piece_index] = 0
        if writer:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, BrokenPipeError, OSError):
                pass 

#نمایش پیشرفت دانلود: هرثانیه درصد پیشرفت دانلود .تعداد قعات دانلود شده و سرعت دانلود
async def show_progress():
    zaman_shoroo = time.time()
    while tedad_download_shode < tedad_kol_piece_ha:
        pishraft = (tedad_download_shode / tedad_kol_piece_ha) * 100
        elapsed_time = time.time() - zaman_shoroo
        download_speed = 0
        form = "KB/s"
        if elapsed_time > 0:
            total_downloaded_bytes = tedad_download_shode * etelaat_torrent['piece_length']
            download_speed = (total_downloaded_bytes / 1024) / elapsed_time
            if download_speed>1024:
                download_speed/=1024
                form ="MB/s"
        sys.stdout.write(f"\rProgress: {pishraft:.2f}% | Downloaded: {tedad_download_shode}/{tedad_kol_piece_ha} | Speed: {download_speed:.2f} {form} ")        
        sys.stdout.flush()
        await asyncio.sleep(1)

#تابع main
async def main():
    global etelaat_torrent, shenase_hamta, vaziat_piece_ha, dade_piece_ha, file_ha_baz
    if len(sys.argv) < 2:
        print("Usage: python file.py <torrent file>")
        return
    masir_torrent = sys.argv[1]
    etelaat_torrent = khundan_file_torrent(masir_torrent)
    shenase_hamta = b'-PY0102-' + ''.join(random.choices(string.ascii_letters + string.digits, k=12)).encode()
    print(f"Starting download for: {etelaat_torrent['files'][0]['path']}...")
    for f in etelaat_torrent['files']:
        dir_name = os.path.dirname(f['path'])
        if dir_name and not os.path.exists(dir_name):
            os.makedirs(dir_name)
        handle = open(f['path'], 'wb')
        file_ha_baz.append(handle)
    vaziat_piece_ha = [0] * tedad_kol_piece_ha
    num_blocks_per_piece = (etelaat_torrent['piece_length'] + ANDAZEYE_BLOCK - 1) // ANDAZEYE_BLOCK
    dade_piece_ha = [[None] * num_blocks_per_piece for _ in range(tedad_kol_piece_ha)]
    
    loop = asyncio.get_running_loop()
    hamtaha = await loop.run_in_executor(None, gereftan_hamtaha_az_tracker)

    if not hamtaha:
        print("Could not get any peers from the tracker.")
        for handle in file_ha_baz: handle.close()
        return

    print(f"Got {len(hamtaha)} peers from tracker. Starting download...")
    tasks = [worker(ip, port) for ip, port in hamtaha]
    progress_task = asyncio.create_task(show_progress())
    
    await asyncio.gather(*tasks)
    progress_task.cancel()

    for handle in file_ha_baz:
        handle.close()
    print("\nDownload finished or interrupted.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExiting...")
