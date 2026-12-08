pkgname=disk-explorer
pkgver=0.1.0
pkgrel=2
pkgdesc='EraseDisk terminal disk explorer with a live system dashboard'
arch=(any)
depends=(python)
optdepends=('glib2: desktop Trash support via gio')
source=(explorer.py README.md)
package() {
  install -Dm755 "$srcdir/explorer.py" "$pkgdir/usr/bin/EraseDisk"
  ln -s EraseDisk "$pkgdir/usr/bin/disk-explorer"
  install -Dm644 "$srcdir/README.md" "$pkgdir/usr/share/doc/$pkgname/README.md"
}
sha256sums=('e97761d261ec2d9058cd5de16660e4bc2fa2dae2ab1ace55ae3fc50a34d7f722'
            '95bfc26ff0be74bc1c236cd77b938545eb6a875549ab3da5d3083f3a0ac9e9e9')
