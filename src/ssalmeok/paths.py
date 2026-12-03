"""쌀먹 - 파일 위치 (py / exe 공통). 그림·글꼴·아이콘(resources/)과 공지·업데이트 노트(releases/)를 찾습니다."""
import os
import sys

# py로 실행할 때는 프로젝트 폴더(src 의 바로 위), exe(PyInstaller)로 실행할 때는 exe 안에 묶인 폴더.
# 두 곳 모두 그 아래에 resources/(그림·글꼴·아이콘)와 releases/(공지·업데이트 노트)가 같은 모양으로 있습니다.
# 이 파일은 src/ssalmeok/paths.py 이므로 프로젝트 폴더는 세 단계 위입니다.
APP_ROOT = getattr(sys, "_MEIPASS",
                   os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def resource_path(name):
    """resources/ 안의 파일 경로 (예: resource_path("images/coin_16px.png"))"""
    return os.path.join(APP_ROOT, "resources", name)


def release_path(name=""):
    """releases/ 안의 파일 경로 (공지.md, <버전>.md)"""
    return os.path.join(APP_ROOT, "releases", name)
