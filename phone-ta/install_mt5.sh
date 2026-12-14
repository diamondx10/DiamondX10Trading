#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — cài MT5 desktop lên Android/ARM qua proot Ubuntu + Hangover.
#
# THỬ NGHIỆM. MT5 là chương trình Windows x86-64; trên điện thoại ARM nó
# chạy qua Hangover (Wine ARM64 dùng giả lập FEX) trong proot Ubuntu.
# Cần ~3-4 GB trống, cắm sạc, khoảng 20-40 phút. Giao diện MT5 xem qua
# Termux:X11 hoặc VNC. MT5 trên điện thoại là nguồn dữ liệu FTMO cho
# phone_ta.py (qua cầu nối bridge) và cho backtest/live Android.
# Đăng nhập tài khoản FTMO trong MT5 là bước tay của ông chủ.
set -e
cd "$(dirname "$0")"

echo "== Cài MT5 desktop (Hangover) — thử nghiệm =="
echo "Cần: ~3-4 GB trống, cắm sạc, mạng ổn định. Ước lượng 20-40 phút."
echo "Nếu một bước lỗi, script dừng tại đó và in rõ bước nào — TA điện thoại không bị ảnh hưởng."

echo "-- 1/5 Cài proot-distro và Ubuntu --"
pkg install -y proot-distro wget
# proot-distro đổi bố cục thư mục theo phiên bản (installed-rootfs/
# ở bản cũ, containers/<tên>/rootfs ở bản 5.x). Kiểm tra cả hai;
# container đã có thì bỏ qua, không cài lại (lỗi "already exists"
# từng làm dừng cài đặt trên máy thật 2026-12-14).
ubuntu_rootfs() {
  if [ -d "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu" ]; then
    echo "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu"
  elif [ -d "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs" ]; then
    echo "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
  fi
}
if [ -n "$(ubuntu_rootfs)" ]; then
  echo "Container Ubuntu đã tồn tại — bỏ qua bước cài, tiếp tục."
elif ! proot-distro install ubuntu; then
  if [ -n "$(ubuntu_rootfs)" ] || proot-distro list 2>/dev/null | grep -qi "ubuntu"; then
    echo "Container Ubuntu đã tồn tại — tiếp tục."
  else
    echo "Cài container Ubuntu thất bại — xem lỗi ở trên."
    exit 1
  fi
fi

echo "-- 2/5 Trong Ubuntu: cài Hangover 11.4 (ARM64) --"
proot-distro login ubuntu -- bash -lc '
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y wget xvfb x11vnc ca-certificates
cd /tmp
if [ ! -f hangover.tar ]; then
  wget -O hangover.tar https://github.com/AndreRH/hangover/releases/download/hangover-11.4/hangover_11.4_ubuntu2404_noble_arm64.tar
fi
mkdir -p hangover && tar -xf hangover.tar -C hangover
apt-get install -y ./hangover/*.deb
wine --version
'

echo "-- 2b/5 Biên dịch shim execmod (Android chặn mprotect PROT_EXEC trên file app-data) --"
# Lỗi thật 2026-12-14: wineboot chết với "map_image_into_view
# failed to set 60000020 protection on ntdll.dll, noexec
# filesystem?" — SELinux Android chặn execmod (mprotect thêm
# PROT_EXEC lên mapping file đã COW). Shim LD_PRELOAD chặn
# mprotect/mmap bị từ chối EPERM/EACCES rồi thay vùng nhớ bằng
# bản sao anonymous (execmem được phép) tại cùng địa chỉ.
proot-distro login ubuntu -- bash -lc '
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get install -y gcc libc6-dev
cat > /tmp/dx10-execmod-shim.c <<EOF
#define _GNU_SOURCE
#include <sys/mman.h>
#include <dlfcn.h>
#include <errno.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdint.h>

static int (*real_mprotect)(void *, size_t, int);
static void *(*real_mmap)(void *, size_t, int, int, int, off_t);

__attribute__((constructor)) static void dx10_shim_init(void) {
    real_mprotect = dlsym(RTLD_NEXT, "mprotect");
    real_mmap = dlsym(RTLD_NEXT, "mmap");
}

int mprotect(void *addr, size_t len, int prot) {
    int r = real_mprotect(addr, len, prot);
    if (r == 0 || !(prot & PROT_EXEC)) return r;
    if (errno != EACCES && errno != EPERM) return r;
    long ps = sysconf(_SC_PAGESIZE);
    uintptr_t start = (uintptr_t)addr & ~(uintptr_t)(ps - 1);
    uintptr_t end = ((uintptr_t)addr + len + ps - 1) & ~(uintptr_t)(ps - 1);
    size_t total = (size_t)(end - start);
    void *buf = malloc(total);
    if (!buf) return r;
    memcpy(buf, (void *)start, total);
    void *p = real_mmap((void *)start, total, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    if (p == MAP_FAILED) { free(buf); return r; }
    memcpy((void *)start, buf, total);
    free(buf);
    return real_mprotect((void *)start, total, prot);
}

static void *dx10_mmap_impl(void *addr, size_t len, int prot, int flags,
                            int fd, off_t off) {
    void *p = real_mmap(addr, len, prot, flags, fd, off);
    if (p != MAP_FAILED || !(prot & PROT_EXEC) || fd < 0) return p;
    if (errno != EACCES && errno != EPERM) return p;
    int saved = errno;
    int aflags = (flags & ~MAP_SHARED) | MAP_PRIVATE | MAP_ANONYMOUS;
    void *q = real_mmap(addr, len, PROT_READ | PROT_WRITE, aflags, -1, 0);
    if (q == MAP_FAILED) { errno = saved; return p; }
    size_t done = 0;
    while (done < len) {
        ssize_t n = pread(fd, (char *)q + done, len - done, off + (off_t)done);
        if (n <= 0) break;
        done += (size_t)n;
    }
    real_mprotect(q, len, prot);
    return q;
}

void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {
    return dx10_mmap_impl(addr, len, prot, flags, fd, off);
}

void *mmap64(void *addr, size_t len, int prot, int flags, int fd, off64_t off) {
    return dx10_mmap_impl(addr, len, prot, flags, fd, (off_t)off);
}
EOF
gcc -shared -fPIC -O2 -o /usr/local/lib/dx10-execmod-shim.so /tmp/dx10-execmod-shim.c -ldl
echo "shim execmod: /usr/local/lib/dx10-execmod-shim.so"
'

echo "-- 3/5 Tạo Wine prefix và cài MT5 --"
# Ghi log bước 3 ra file + in đuôi log khi lỗi: lỗi bước này từng
# trôi khỏi màn hình trên máy thật (2026-12-14) nên không chẩn
# đoán được. Marker 3a-3d cho biết dừng ở đâu.
set -o pipefail
proot-distro login ubuntu -- bash -lc '
set -e
export WINEPREFIX=/root/.mt5 WINEARCH=win64 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
echo "3a: bật Xvfb :55..."
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
sleep 2
echo "3b: wineboot --init (dưới FEX có thể mất vài phút)..."
timeout 900 wine wineboot --init
echo "3c: tải mt5setup.exe..."
cd /tmp
if [ ! -f mt5setup.exe ]; then
  wget -O mt5setup.exe https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe
fi
ls -la mt5setup.exe
echo "3d: chạy mt5setup.exe /auto (tối đa 15 phút)..."
timeout 900 wine mt5setup.exe /auto || true
sleep 5
if [ -f "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" ]; then
  echo "MT5 đã cài: terminal64.exe tồn tại"
else
  echo "Cài MT5 chưa xong — terminal64.exe không tồn tại."
  ls -la "/root/.mt5/drive_c/Program Files/" 2>/dev/null || true
  exit 1
fi
' 2>&1 | tee "$HOME/mt5-install.log" || {
  echo "== Bước 3 lỗi — 40 dòng cuối của ~/mt5-install.log =="
  tail -40 "$HOME/mt5-install.log"
  echo "Gửi đoạn log trên cho Muse để chẩn đoán. Chạy lại: bash run.sh"
  exit 1
}

echo "-- 4/5 Tạo lệnh bật MT5 --"
cat > "$HOME/mt5.sh" <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
# Bật MT5 desktop (Hangover trong proot Ubuntu), màn hình ảo :55.
proot-distro login ubuntu -- bash -lc '
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
sleep 1
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable
'
EOS
chmod +x "$HOME/mt5.sh"

echo "-- 5/5 Xong --"
echo "Bật MT5 bằng: bash ~/mt5.sh   (run.sh cũng tự bật khi thấy MT5 đã cài)"
echo "Xem màn hình MT5: cài Termux:X11 (F-Droid) hoặc VNC vào display :55."
echo "Đăng nhập tài khoản FTMO trong MT5 là bước tay của ông chủ."
