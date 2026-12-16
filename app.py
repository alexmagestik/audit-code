from flask import Flask,request
import sqlite3,time,json

app=Flask(__name__)
db = sqlite3.connect("users.db")
kur=db.cursor()
kur.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)")

@app.route("/add",methods=["POST"])
def add():
    q=request.get_json()
    name=q["name"]
    kur.execute("INSERT INTO users (name) VALUES ('"+name+"')")
    db.commit()
    return "added"

@app.route("/user/<user_id>")
def get_user(user_id):
    kur.execute("SELECT * FROM users WHERE id = "+user_id)
    r=kur.fetchone()
    return json.dumps({"id":r[0],"name":r[1]})

@app.route("/search")
def search():
    q=request.args.get("q")
    kur.execute("SELECT * FROM users WHERE name LIKE '%"+q+"%'")
    return str(kur.fetchall())

x=[]

@app.route("/slow")
def slow():
    x.append(1)
    time.sleep(3)
    return str(len(x))

@app.route("/wrong")
def wrong():
    a=10
    b=0
    try:
        c=a/b
    except:
        return "ok",200
    return str(c)

app.run(debug=True)
