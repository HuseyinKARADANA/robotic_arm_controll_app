"""
CNC 5-Eksen Kontrol Arayüzü
İki Arduino ile X, Y, Z, D, E eksenlerini step sayısı ile kontrol eder
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import serial
import serial.tools.list_ports
import threading
import time
import re
from dataclasses import dataclass
from typing import Optional, List, Tuple

# Renk şeması - Koyu tema
COLORS = {
    'bg_dark': '#0d1117',
    'bg_card': '#161b22',
    'bg_input': '#21262d',
    'border': '#30363d',
    'text': '#c9d1d9',
    'text_dim': '#8b949e',
    'accent_blue': '#58a6ff',
    'accent_green': '#3fb950',
    'accent_red': '#f85149',
    'accent_orange': '#d29922',
    'accent_purple': '#a371f7',
}

@dataclass
class AxisState:
    position: int = 0
    running: bool = False
    speed: int = 500

class SerialConnection:
    def __init__(self):
        self.serial: Optional[serial.Serial] = None
        self.connected = False
        self.device_id = ""
        self.read_thread: Optional[threading.Thread] = None
        self.running = False
        self.callback = None
        
    def connect(self, port: str, baudrate: int = 115200) -> bool:
        try:
            self.serial = serial.Serial(port, baudrate, timeout=0.1)
            time.sleep(2)  # Arduino reset bekle
            self.connected = True
            self.running = True
            self.read_thread = threading.Thread(target=self._read_loop, daemon=True)
            self.read_thread.start()
            return True
        except Exception as e:
            print(f"Bağlantı hatası: {e}")
            return False
    
    def disconnect(self):
        self.running = False
        self.connected = False
        if self.serial:
            self.serial.close()
            self.serial = None
    
    def send(self, command: str):
        if self.connected and self.serial:
            try:
                self.serial.write(f"{command}\n".encode())
            except Exception as e:
                print(f"Gönderim hatası: {e}")
    
    def _read_loop(self):
        while self.running:
            if self.serial and self.serial.in_waiting:
                try:
                    line = self.serial.readline().decode().strip()
                    if line and self.callback:
                        self.callback(self.device_id, line)
                except:
                    pass
            time.sleep(0.01)

class AxisControl(tk.Frame):
    """Tek bir eksen için kontrol paneli"""
    
    def __init__(self, parent, axis_name: str, color: str, send_callback):
        super().__init__(parent, bg=COLORS['bg_card'])
        self.axis_name = axis_name
        self.color = color
        self.send_callback = send_callback
        self.state = AxisState()
        
        self._create_widgets()
    
    def _create_widgets(self):
        # Ana çerçeve
        self.configure(highlightbackground=self.color, highlightthickness=2)
        
        # Başlık
        header = tk.Frame(self, bg=self.color)
        header.pack(fill='x', padx=2, pady=2)
        
        tk.Label(
            header, 
            text=f"  {self.axis_name} EKSENİ  ",
            font=('Consolas', 14, 'bold'),
            bg=self.color,
            fg='white'
        ).pack(pady=5)
        
        # İçerik
        content = tk.Frame(self, bg=COLORS['bg_card'])
        content.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Pozisyon göstergesi
        pos_frame = tk.Frame(content, bg=COLORS['bg_card'])
        pos_frame.pack(fill='x', pady=5)
        
        tk.Label(
            pos_frame,
            text="POZİSYON:",
            font=('Consolas', 9),
            bg=COLORS['bg_card'],
            fg=COLORS['text_dim']
        ).pack(side='left')
        
        self.pos_label = tk.Label(
            pos_frame,
            text="0",
            font=('Consolas', 16, 'bold'),
            bg=COLORS['bg_card'],
            fg=self.color
        )
        self.pos_label.pack(side='right')
        
        # Durum göstergesi
        self.status_label = tk.Label(
            content,
            text="● HAZIR",
            font=('Consolas', 10),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_green']
        )
        self.status_label.pack(pady=5)
        
        # Step girişi
        step_frame = tk.Frame(content, bg=COLORS['bg_card'])
        step_frame.pack(fill='x', pady=10)
        
        tk.Label(
            step_frame,
            text="Step Sayısı:",
            font=('Consolas', 10),
            bg=COLORS['bg_card'],
            fg=COLORS['text']
        ).pack(anchor='w')
        
        self.step_entry = tk.Entry(
            step_frame,
            font=('Consolas', 12),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            insertbackground=COLORS['text'],
            relief='flat',
            width=15
        )
        self.step_entry.insert(0, "1000")
        self.step_entry.pack(fill='x', pady=5)
        
        # Hareket butonları
        btn_frame = tk.Frame(content, bg=COLORS['bg_card'])
        btn_frame.pack(fill='x', pady=5)
        
        self.btn_back = tk.Button(
            btn_frame,
            text="◀ GERİ",
            font=('Consolas', 11, 'bold'),
            bg=self.color,
            fg='white',
            activebackground=COLORS['bg_input'],
            relief='flat',
            cursor='hand2',
            command=lambda: self._move(False)
        )
        self.btn_back.pack(side='left', expand=True, fill='x', padx=2)
        
        self.btn_forward = tk.Button(
            btn_frame,
            text="İLERİ ▶",
            font=('Consolas', 11, 'bold'),
            bg=self.color,
            fg='white',
            activebackground=COLORS['bg_input'],
            relief='flat',
            cursor='hand2',
            command=lambda: self._move(True)
        )
        self.btn_forward.pack(side='right', expand=True, fill='x', padx=2)
        
        # Hız ayarı
        speed_frame = tk.Frame(content, bg=COLORS['bg_card'])
        speed_frame.pack(fill='x', pady=10)
        
        tk.Label(
            speed_frame,
            text="Hız (µs):",
            font=('Consolas', 10),
            bg=COLORS['bg_card'],
            fg=COLORS['text']
        ).pack(anchor='w')
        
        speed_input_frame = tk.Frame(speed_frame, bg=COLORS['bg_card'])
        speed_input_frame.pack(fill='x')
        
        self.speed_entry = tk.Entry(
            speed_input_frame,
            font=('Consolas', 11),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            insertbackground=COLORS['text'],
            relief='flat',
            width=10
        )
        self.speed_entry.insert(0, "500")
        self.speed_entry.pack(side='left', fill='x', expand=True, pady=5)
        
        tk.Button(
            speed_input_frame,
            text="AYARLA",
            font=('Consolas', 9),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            activebackground=COLORS['border'],
            relief='flat',
            cursor='hand2',
            command=self._set_speed
        ).pack(side='right', padx=5)
        
        # Durdur butonu
        tk.Button(
            content,
            text="⬛ DURDUR",
            font=('Consolas', 10, 'bold'),
            bg=COLORS['accent_red'],
            fg='white',
            activebackground='#d73a49',
            relief='flat',
            cursor='hand2',
            command=self._stop
        ).pack(fill='x', pady=5)
    
    def _move(self, forward: bool):
        try:
            steps = int(self.step_entry.get())
            sign = '+' if forward else '-'
            self.send_callback(self.axis_name, f"{self.axis_name}{sign}{steps}")
        except ValueError:
            messagebox.showerror("Hata", "Geçerli bir step sayısı girin!")
    
    def _set_speed(self):
        try:
            speed = int(self.speed_entry.get())
            self.send_callback(self.axis_name, f"V{self.axis_name}{speed}")
        except ValueError:
            messagebox.showerror("Hata", "Geçerli bir hız değeri girin!")
    
    def _stop(self):
        self.send_callback(self.axis_name, "!")
    
    def update_position(self, pos: int):
        self.state.position = pos
        self.pos_label.config(text=str(pos))
    
    def update_status(self, running: bool):
        self.state.running = running
        if running:
            self.status_label.config(text="● HAREKET", fg=COLORS['accent_orange'])
        else:
            self.status_label.config(text="● HAZIR", fg=COLORS['accent_green'])


def parse_command_file(content: str) -> List[List[Tuple[str, int, int]]]:
    """
    TXT dosyasını parse eder.
    - Aynı satırdaki komutlar (| ile ayrılmış) = paralel (aynı anda)
    - Yeni satır = sıralı (önceki blok bitince)
    - Komut formatı: Eksen±Step,Hız  örnek: X+1000,500  veya Z-200,600
    Boş satır ve # ile başlayan satırlar yok sayılır.
    """
    blocks: List[List[Tuple[str, int, int]]] = []
    # Komut: X+1000,500 veya X-200,600 veya Z+100 (hız varsayılan 500)
    cmd_re = re.compile(r'^\s*([XYZDE])\s*([+-]?)\s*(\d+)\s*(?:,\s*(\d+))?\s*$', re.IGNORECASE)
    
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        current_block: List[Tuple[str, int, int]] = []
        for part in line.split('|'):
            part = part.strip()
            if not part:
                continue
            m = cmd_re.match(part)
            if m:
                axis, sign, steps_str, speed_str = m.group(1).upper(), m.group(2), m.group(3), m.group(4)
                steps = int(steps_str)
                if sign == '-':
                    steps = -steps
                speed = int(speed_str) if speed_str else 500
                speed = max(200, min(10000, speed))
                current_block.append((axis, steps, speed))
        if current_block:
            blocks.append(current_block)
    return blocks


class CNCControllerApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CNC 5-Eksen Step Kontrol")
        self.root.configure(bg=COLORS['bg_dark'])
        self.root.geometry("1100x700")
        self.root.minsize(900, 600)
        
        # Seri bağlantılar
        self.arduino1 = SerialConnection()  # X, Y, Z
        self.arduino1.device_id = "1"
        self.arduino1.callback = self._on_serial_receive
        
        self.arduino2 = SerialConnection()  # D, E
        self.arduino2.device_id = "2"
        self.arduino2.callback = self._on_serial_receive
        
        # Eksen kontrolleri
        self.axis_controls = {}
        
        # Dosyadan çalıştırma: paralel/sıralı blok bekleme
        self._file_run_lock = threading.Lock()
        self._pending_axes: set = set()
        self._block_done_event = threading.Event()
        self._file_run_abort = False
        self._file_run_thread: Optional[threading.Thread] = None
        
        self._create_ui()
        self._refresh_ports()
    
    def _create_ui(self):
        # Başlık
        header = tk.Frame(self.root, bg=COLORS['bg_dark'])
        header.pack(fill='x', padx=20, pady=15)
        
        tk.Label(
            header,
            text="⚙ CNC 5-EKSEN STEP KONTROL",
            font=('Consolas', 20, 'bold'),
            bg=COLORS['bg_dark'],
            fg=COLORS['accent_blue']
        ).pack(side='left')
        
        # Sağ üst - Genel kontroller
        ctrl_frame = tk.Frame(header, bg=COLORS['bg_dark'])
        ctrl_frame.pack(side='right')
        
        tk.Button(
            ctrl_frame,
            text="🔄 Portları Yenile",
            font=('Consolas', 10),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            activebackground=COLORS['border'],
            relief='flat',
            cursor='hand2',
            command=self._refresh_ports
        ).pack(side='left', padx=5)
        
        tk.Button(
            ctrl_frame,
            text="⬛ TÜM DURDUR",
            font=('Consolas', 10, 'bold'),
            bg=COLORS['accent_red'],
            fg='white',
            activebackground='#d73a49',
            relief='flat',
            cursor='hand2',
            command=self._stop_all
        ).pack(side='left', padx=5)
        
        tk.Button(
            ctrl_frame,
            text="🔃 Sıfırla",
            font=('Consolas', 10),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            activebackground=COLORS['border'],
            relief='flat',
            cursor='hand2',
            command=self._reset_all
        ).pack(side='left', padx=5)
        
        # Bağlantı paneli
        conn_frame = tk.Frame(self.root, bg=COLORS['bg_card'])
        conn_frame.pack(fill='x', padx=20, pady=10)
        
        # Arduino 1 bağlantısı
        ard1_frame = tk.Frame(conn_frame, bg=COLORS['bg_card'])
        ard1_frame.pack(side='left', fill='x', expand=True, padx=10, pady=10)
        
        tk.Label(
            ard1_frame,
            text="ARDUINO 1 (X, Y, Z)",
            font=('Consolas', 11, 'bold'),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_blue']
        ).pack(anchor='w')
        
        ard1_conn = tk.Frame(ard1_frame, bg=COLORS['bg_card'])
        ard1_conn.pack(fill='x', pady=5)
        
        self.port1_combo = ttk.Combobox(ard1_conn, font=('Consolas', 10), width=15)
        self.port1_combo.pack(side='left', padx=5)
        
        self.conn1_btn = tk.Button(
            ard1_conn,
            text="BAĞLAN",
            font=('Consolas', 10),
            bg=COLORS['accent_green'],
            fg='white',
            activebackground='#2ea043',
            relief='flat',
            cursor='hand2',
            command=lambda: self._toggle_connection(1)
        )
        self.conn1_btn.pack(side='left', padx=5)
        
        self.status1_label = tk.Label(
            ard1_conn,
            text="● Bağlı Değil",
            font=('Consolas', 10),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_red']
        )
        self.status1_label.pack(side='left', padx=10)
        
        # Arduino 2 bağlantısı
        ard2_frame = tk.Frame(conn_frame, bg=COLORS['bg_card'])
        ard2_frame.pack(side='right', fill='x', expand=True, padx=10, pady=10)
        
        tk.Label(
            ard2_frame,
            text="ARDUINO 2 (D, E)",
            font=('Consolas', 11, 'bold'),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_purple']
        ).pack(anchor='w')
        
        ard2_conn = tk.Frame(ard2_frame, bg=COLORS['bg_card'])
        ard2_conn.pack(fill='x', pady=5)
        
        self.port2_combo = ttk.Combobox(ard2_conn, font=('Consolas', 10), width=15)
        self.port2_combo.pack(side='left', padx=5)
        
        self.conn2_btn = tk.Button(
            ard2_conn,
            text="BAĞLAN",
            font=('Consolas', 10),
            bg=COLORS['accent_green'],
            fg='white',
            activebackground='#2ea043',
            relief='flat',
            cursor='hand2',
            command=lambda: self._toggle_connection(2)
        )
        self.conn2_btn.pack(side='left', padx=5)
        
        self.status2_label = tk.Label(
            ard2_conn,
            text="● Bağlı Değil",
            font=('Consolas', 10),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_red']
        )
        self.status2_label.pack(side='left', padx=10)
        
        # Dosyadan çalıştır paneli
        file_frame = tk.Frame(self.root, bg=COLORS['bg_card'])
        file_frame.pack(fill='x', padx=20, pady=5)
        
        tk.Label(
            file_frame,
            text="📄 Dosyadan Otomatik Hareket:",
            font=('Consolas', 11, 'bold'),
            bg=COLORS['bg_card'],
            fg=COLORS['accent_blue']
        ).pack(side='left', padx=5, pady=8)
        
        self.file_path_var = tk.StringVar()
        file_entry = tk.Entry(
            file_frame,
            textvariable=self.file_path_var,
            font=('Consolas', 10),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            insertbackground=COLORS['text'],
            relief='flat',
            width=45
        )
        file_entry.pack(side='left', padx=5, pady=5)
        
        tk.Button(
            file_frame,
            text="Dosya Seç",
            font=('Consolas', 10),
            bg=COLORS['bg_input'],
            fg=COLORS['text'],
            activebackground=COLORS['border'],
            relief='flat',
            cursor='hand2',
            command=self._browse_file
        ).pack(side='left', padx=2)
        
        self.file_run_btn = tk.Button(
            file_frame,
            text="▶ Çalıştır",
            font=('Consolas', 10, 'bold'),
            bg=COLORS['accent_green'],
            fg='white',
            activebackground='#2ea043',
            relief='flat',
            cursor='hand2',
            command=self._start_file_run
        )
        self.file_run_btn.pack(side='left', padx=5)
        
        self.file_stop_btn = tk.Button(
            file_frame,
            text="⬛ Durdur",
            font=('Consolas', 10),
            bg=COLORS['accent_red'],
            fg='white',
            activebackground='#d73a49',
            relief='flat',
            cursor='hand2',
            command=self._abort_file_run
        )
        self.file_stop_btn.pack(side='left', padx=2)
        self.file_stop_btn.config(state='disabled')
        
        self.file_status_label = tk.Label(
            file_frame,
            text="Hazır",
            font=('Consolas', 9),
            bg=COLORS['bg_card'],
            fg=COLORS['text_dim']
        )
        self.file_status_label.pack(side='left', padx=10)
        
        # Eksen kontrolleri
        axes_frame = tk.Frame(self.root, bg=COLORS['bg_dark'])
        axes_frame.pack(fill='both', expand=True, padx=20, pady=10)
        
        # Eksen renkleri
        axis_colors = {
            'X': '#f85149',  # Kırmızı
            'Y': '#3fb950',  # Yeşil
            'Z': '#58a6ff',  # Mavi
            'D': '#d29922',  # Turuncu
            'E': '#a371f7',  # Mor
        }
        
        # 5 eksen paneli
        for axis in ['X', 'Y', 'Z', 'D', 'E']:
            ctrl = AxisControl(
                axes_frame,
                axis,
                axis_colors[axis],
                self._send_command
            )
            ctrl.pack(side='left', fill='both', expand=True, padx=5, pady=5)
            self.axis_controls[axis] = ctrl
        
        # Alt bilgi çubuğu
        footer = tk.Frame(self.root, bg=COLORS['bg_card'])
        footer.pack(fill='x', side='bottom')
        
        tk.Label(
            footer,
            text="📡 Seri Mesajlar:",
            font=('Consolas', 9),
            bg=COLORS['bg_card'],
            fg=COLORS['text_dim']
        ).pack(side='left', padx=10, pady=5)
        
        self.log_label = tk.Label(
            footer,
            text="Bağlantı bekleniyor...",
            font=('Consolas', 9),
            bg=COLORS['bg_card'],
            fg=COLORS['text']
        )
        self.log_label.pack(side='left', fill='x', expand=True, pady=5)
    
    def _refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port1_combo['values'] = ports
        self.port2_combo['values'] = ports
        if ports:
            self.port1_combo.set(ports[0])
            if len(ports) > 1:
                self.port2_combo.set(ports[1])
            else:
                self.port2_combo.set(ports[0])
    
    def _toggle_connection(self, arduino_num: int):
        if arduino_num == 1:
            if self.arduino1.connected:
                self.arduino1.disconnect()
                self.conn1_btn.config(text="BAĞLAN", bg=COLORS['accent_green'])
                self.status1_label.config(text="● Bağlı Değil", fg=COLORS['accent_red'])
            else:
                port = self.port1_combo.get()
                if port and self.arduino1.connect(port):
                    self.conn1_btn.config(text="KES", bg=COLORS['accent_red'])
                    self.status1_label.config(text="● Bağlı", fg=COLORS['accent_green'])
                    self._log(f"Arduino 1 bağlandı: {port}")
                else:
                    messagebox.showerror("Hata", f"Arduino 1'e bağlanılamadı: {port}")
        else:
            if self.arduino2.connected:
                self.arduino2.disconnect()
                self.conn2_btn.config(text="BAĞLAN", bg=COLORS['accent_green'])
                self.status2_label.config(text="● Bağlı Değil", fg=COLORS['accent_red'])
            else:
                port = self.port2_combo.get()
                if port and self.arduino2.connect(port):
                    self.conn2_btn.config(text="KES", bg=COLORS['accent_red'])
                    self.status2_label.config(text="● Bağlı", fg=COLORS['accent_green'])
                    self._log(f"Arduino 2 bağlandı: {port}")
                else:
                    messagebox.showerror("Hata", f"Arduino 2'ye bağlanılamadı: {port}")
    
    def _send_command(self, axis: str, command: str):
        if axis in ['X', 'Y', 'Z']:
            if self.arduino1.connected:
                self.arduino1.send(command)
                self._log(f"[ARD1] Gönderildi: {command}")
            else:
                messagebox.showwarning("Uyarı", "Arduino 1 bağlı değil!")
        elif axis in ['D', 'E']:
            if self.arduino2.connected:
                self.arduino2.send(command)
                self._log(f"[ARD2] Gönderildi: {command}")
            else:
                messagebox.showwarning("Uyarı", "Arduino 2 bağlı değil!")
    
    def _on_serial_receive(self, device_id: str, message: str):
        self._log(f"[ARD{device_id}] {message}")
        
        # Durum mesajını parse et
        if message.startswith("STATUS"):
            self._parse_status(message)
        elif message.startswith("DONE"):
            parts = message.split()
            if len(parts) >= 2:
                axis = parts[1]
                if axis in self.axis_controls:
                    self.root.after(0, lambda: self.axis_controls[axis].update_status(False))
                # Dosyadan çalıştırma: bu eksen blok tamamlandı say
                with self._file_run_lock:
                    if axis in self._pending_axes:
                        self._pending_axes.discard(axis)
                        if not self._pending_axes:
                            self._block_done_event.set()
    
    def _parse_status(self, status: str):
        # STATUS 1 X:1000/S Y:500/R Z:0/S
        parts = status.split()
        for part in parts[2:]:  # STATUS ve ID'yi atla
            if ':' in part:
                axis_info = part.split(':')
                axis = axis_info[0]
                if '/' in axis_info[1]:
                    pos_status = axis_info[1].split('/')
                    pos = int(pos_status[0])
                    running = pos_status[1] == 'R'
                    
                    if axis in self.axis_controls:
                        ctrl = self.axis_controls[axis]
                        self.root.after(0, lambda c=ctrl, p=pos: c.update_position(p))
                        self.root.after(0, lambda c=ctrl, r=running: c.update_status(r))
    
    def _stop_all(self):
        if self.arduino1.connected:
            self.arduino1.send("!")
        if self.arduino2.connected:
            self.arduino2.send("!")
        self._log("TÜM EKSENLER DURDURULDU")
    
    def _reset_all(self):
        if self.arduino1.connected:
            self.arduino1.send("R")
        if self.arduino2.connected:
            self.arduino2.send("R")
        for ctrl in self.axis_controls.values():
            ctrl.update_position(0)
        self._log("TÜM POZİSYONLAR SIFIRLANDI")
    
    def _browse_file(self):
        path = filedialog.askopenfilename(
            title="Komut dosyası seç",
            filetypes=[("Metin dosyası", "*.txt"), ("Tüm dosyalar", "*.*")]
        )
        if path:
            self.file_path_var.set(path)
    
    def _start_file_run(self):
        path = self.file_path_var.get().strip()
        if not path:
            messagebox.showwarning("Uyarı", "Önce bir komut dosyası seçin.")
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            messagebox.showerror("Hata", f"Dosya okunamadı: {e}")
            return
        blocks = parse_command_file(content)
        if not blocks:
            messagebox.showwarning("Uyarı", "Dosyada geçerli komut bulunamadı.")
            return
        if not self.arduino1.connected and not self.arduino2.connected:
            messagebox.showwarning("Uyarı", "En az bir Arduino'ya bağlanın.")
            return
        self._file_run_abort = False
        self.file_run_btn.config(state='disabled')
        self.file_stop_btn.config(state='normal')
        self._file_run_thread = threading.Thread(
            target=self._run_file_worker,
            args=(blocks,),
            daemon=True
        )
        self._file_run_thread.start()
    
    def _abort_file_run(self):
        self._file_run_abort = True
        self._stop_all()
        self._block_done_event.set()
    
    def _run_file_worker(self, blocks: List[List[Tuple[str, int, int]]]):
        """Dosyadaki blokları sırayla çalıştırır. Aynı bloktaki komutlar paralel gönderilir."""
        total = len(blocks)
        try:
            for i, block in enumerate(blocks):
                if self._file_run_abort:
                    break
                axes_in_block = {ax for ax, _, _ in block}
                with self._file_run_lock:
                    self._pending_axes = set(axes_in_block)
                self._block_done_event.clear()
                
                # Hız ve hareket komutlarını gönder (paralel = aynı anda her iki Arduino'ya)
                for axis, steps, speed in block:
                    sign = '+' if steps >= 0 else '-'
                    steps_abs = abs(steps)
                    self._send_command(axis, f"V{axis}{speed}")
                    time.sleep(0.02)
                    self._send_command(axis, f"{axis}{sign}{steps_abs}")
                
                # Blok tamamlanana kadar bekle (veya iptal)
                self.root.after(0, lambda i=i, t=total: self._file_status_update(f"Blok {i+1}/{t} çalışıyor..."))
                while not self._file_run_abort:
                    if self._block_done_event.wait(timeout=0.2):
                        break
                    # Tüm eksenler durdu mu kontrol (timeout ile)
                    with self._file_run_lock:
                        if not self._pending_axes:
                            break
            
            self.root.after(0, self._file_run_finished)
        except Exception as e:
            self.root.after(0, lambda err=str(e): self._file_run_finished(err))
    
    def _file_status_update(self, text: str):
        self.file_status_label.config(text=text)
    
    def _file_run_finished(self, error: Optional[str] = None):
        self.file_run_btn.config(state='normal')
        self.file_stop_btn.config(state='disabled')
        with self._file_run_lock:
            self._pending_axes.clear()
        if error:
            self.file_status_label.config(text=f"Hata: {error}")
            self._log(f"Dosya çalıştırma hatası: {error}")
        else:
            self.file_status_label.config(text="Tamamlandı")
            self._log("Dosya çalıştırma tamamlandı.")
    
    def _log(self, message: str):
        def update():
            self.log_label.config(text=message)
        self.root.after(0, update)
    
    def run(self):
        # Düzenli durum sorgulama
        def poll_status():
            if self.arduino1.connected:
                self.arduino1.send("?")
            if self.arduino2.connected:
                self.arduino2.send("?")
            self.root.after(500, poll_status)
        
        self.root.after(1000, poll_status)
        self.root.mainloop()
        
        # Temizlik
        self.arduino1.disconnect()
        self.arduino2.disconnect()

if __name__ == "__main__":
    app = CNCControllerApp()
    app.run()

