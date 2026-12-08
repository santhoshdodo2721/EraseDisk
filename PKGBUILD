pkgname=disk-explorer
pkgver=0.1.0
pkgrel=1
pkgdesc='Interactive terminal disk usage explorer'
arch=(any)
depends=(python)
optdepends=('glib2: desktop Trash support via gio')
source=(explorer.py README.md)
package() {
  install -Dm755 "$srcdir/explorer.py" "$pkgdir/usr/bin/disk-explorer"
  install -Dm644 "$srcdir/README.md" "$pkgdir/usr/share/doc/$pkgname/README.md"
}
sha256sums=('10bfb6abc48b23867d9d8e0a7320b73821fe3f54ef25d277c9b428cbe8029c1b'
            '066e24a5efd8b279b72c1b37117a780a63b23fc0af4b1f19043ff2cdc1d6965a')
