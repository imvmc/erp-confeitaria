import tomllib
from sqlalchemy import create_engine, text

with open(".streamlit/secrets.toml", "rb") as f:
    url = tomllib.load(f)["db"]["url"]

engine = create_engine(url)
with engine.connect() as c:
    print(c.execute(text("select count(*) from insumos")).scalar())