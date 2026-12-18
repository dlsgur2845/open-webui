"""merge custom token_jti branch into the 0.14.1 chain

Revision ID: d4f6b8c0e2a3
Revises: 7d2f4b9c1e60, c3e5a7b9d1f2

0.14.0-fix1 계열 운영 DB 는 alembic_version 이 c3e5a7b9d1f2(0.14.0 merge 리비전)이다.
업스트림 0.14.1 은 0.14.0 head 였던 3b7e1c9a5f20 뒤로 리비전 5개
(b475faffe76a → 99c4f364b9c2 → c4a9e2f71b36 → e3b7a1c95d24 → 7d2f4b9c1e60)를 이었고,
그 체인은 c3e5a7b9d1f2 를 모르므로 다시 두 갈래가 된다.

c3e5a7b9d1f2 는 건드리지 않고, 이 merge 리비전으로 두 갈래를 합쳐 head 를 하나로 유지한다.
c3e5a7b9d1f2 에 stamp 된 DB 는 upgrade 시 업스트림 갈래(3b7e1c9a5f20 → 7d2f4b9c1e60)가 순서대로
적용된 뒤 이 리비전에 도달한다. 스키마 변경은 없다.

차기 업스트림 버전으로 올릴 때도 같은 방식으로 한다: 기존 리비전의 down_revision 을
바꾸지 말고, (이 리비전, 새 업스트림 head) 를 부모로 하는 merge 리비전을 새로 추가할 것.
"""

revision = 'd4f6b8c0e2a3'
down_revision = ('7d2f4b9c1e60', 'c3e5a7b9d1f2')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
