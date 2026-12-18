"""merge custom token_jti branch into the 0.14.0 chain

Revision ID: c3e5a7b9d1f2
Revises: 3b7e1c9a5f20, b2d4f6a8c0e1

0.13.5-fix1 계열 운영 DB 는 alembic_version 이 b2d4f6a8c0e1(0.13.5 merge 리비전)이다.
업스트림 0.14.0 은 0.13.5 head 였던 5e7a2c9d4b13 뒤로 리비전 9개(… → 3b7e1c9a5f20)를 이었고,
그 체인은 b2d4f6a8c0e1 을 모르므로 다시 두 갈래가 된다.

b2d4f6a8c0e1 은 건드리지 않고, 이 merge 리비전으로 두 갈래를 합쳐 head 를 하나로 유지한다.
b2d4f6a8c0e1 에 stamp 된 DB 는 upgrade 시 업스트림 갈래(5e7a2c9d4b13 → 3b7e1c9a5f20)가 순서대로
적용된 뒤 이 리비전에 도달한다. 스키마 변경은 없다.

차기 업스트림 버전으로 올릴 때도 같은 방식으로 한다: 기존 리비전의 down_revision 을
바꾸지 말고, (이 리비전, 새 업스트림 head) 를 부모로 하는 merge 리비전을 새로 추가할 것.
"""

revision = 'c3e5a7b9d1f2'
down_revision = ('3b7e1c9a5f20', 'b2d4f6a8c0e1')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
