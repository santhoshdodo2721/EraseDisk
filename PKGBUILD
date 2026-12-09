pkgname=disk-explorer
pkgver=0.1.0
pkgrel=2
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
sha256sums=('02c765c888378611cc7f705804dae1193edc2734a82bc9d28559fbe11ed75b94'
            '357b2250a5f0208a3d6badb467419407476e6f5f7a992d812e706173175dd8bd'
            'c3841940932d2b9e25b5baaa8a4a7a7fe32bc87566749f11862ef47806acf13b')
