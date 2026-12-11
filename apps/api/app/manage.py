"""本地管理命令；禁止用户通过 HTTP 请求自行提升角色权限。"""
import argparse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models.business import User
from app.db.session import engine_for
from app.core.config import get_settings

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['promote-teacher'])
    parser.add_argument('email')
    args = parser.parse_args()
    with Session(engine_for(get_settings().database_url)) as db:
        user = db.scalar(select(User).where(User.email == args.email.casefold(), User.deleted_at.is_(None)))
        if user is None:
            parser.error('账号不存在，请先注册。')
        user.role = 'teacher'
        db.commit()
        print('Teacher role updated.')
