pkgname=disk-explorer
pkgver=0.1.0
pkgrel=1
pkgdesc='EraseDisk terminal disk explorer with a live system dashboard'
arch=(any)
depends=(python)
optdepends=('glib2: desktop Trash support via gio')
source=(explorer.py README.md)
package() {
  install -Dm755 "$srcdir/explorer.py" "$pkgdir/usr/bin/disk-explorer"
  install -Dm644 "$srcdir/README.md" "$pkgdir/usr/share/doc/$pkgname/README.md"
}
sha256sums=('e97761d261ec2d9058cd5de16660e4bc2fa2dae2ab1ace55ae3fc50a34d7f722'
            '7a652c3041eeb4a42330572578d89d8c70a5a2d9ed13d75e76ef9123a09a1e91')
