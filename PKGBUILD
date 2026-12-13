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
sha256sums=('e1863a4c080010314f32bb6699502f74dc016a7aa79460f83b25f02c2f9967e0'
            '9a18f0075bc6fecf1c3857e2105a07761ea071c6feed9c78a3f139bc82ecf365'
            'c3841940932d2b9e25b5baaa8a4a7a7fe32bc87566749f11862ef47806acf13b')
