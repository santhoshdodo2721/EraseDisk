pkgname=erasedisk
pkgver=0.1.2
pkgrel=1
pkgdesc='EraseDisk terminal disk explorer with a live system dashboard'
arch=(any)
license=(MIT)
depends=(python)
optdepends=('glib2: desktop Trash support via gio')
source=(explorer.py README.md LICENSE)
package() {
  install -Dm755 "$srcdir/explorer.py" "$pkgdir/usr/bin/EraseDisk"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
  ln -s EraseDisk "$pkgdir/usr/bin/disk-explorer"
  install -Dm644 "$srcdir/README.md" "$pkgdir/usr/share/doc/$pkgname/README.md"
}
sha256sums=('684c41c758271dcb16bdb6f50f1ea90539a099904c49cea31d66d542edf74ab2'
            '41a4a09898b1187d19df56916e100ff46685b7d14c2713d4b174c25390f09bd1'
            'c3841940932d2b9e25b5baaa8a4a7a7fe32bc87566749f11862ef47806acf13b')
