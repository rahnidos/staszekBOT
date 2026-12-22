from singleton import Singleton
import sqlite3
import json
import os
import sys
from dotenv import load_dotenv

load_dotenv()


def get_home_path():
    load_dotenv()
    hpath = os.environ.get('STASZEKHOME')
    if not hpath:
        sys.exit(
            "STASZEKHOME is not set. Add it to .env or export it, e.g.\n"
            "  STASZEKHOME=/path/to/bot/home/"
        )
    return os.path.join(os.path.expanduser(hpath), '')


@Singleton
class dbConnector(object):

    def __init__(self):
        hpath = get_home_path()
        self.__conn = sqlite3.connect(os.path.join(hpath, 'staszek.db'), check_same_thread=False)
        pass

    def __str__(self):
        return 'Database connection object'

    def select_single(self, q):
        cur = self.__conn.cursor()
        cur.execute(q)
        r = cur.fetchone()
        cur.close()
        if r: return r[0]
        else: return False

    def select_list(self, q):
        cur = self.__conn.cursor()
        cur.execute(q)
        r = cur.fetchall()
        if r: return r
        else: return False

    def execute(self, q):
        #@# TODO: błędy wyrzucić do loggera
        cur = self.__conn.cursor()
        try:
            cur.execute(q)
            self.__conn.commit()
        except:
            return False
        cur.close()
        return True

    def getParam(self, key):
        q = "select value from settings where key='%s'" % (key)
        ret = self.select_single(q)
        return ret
    def setParam(self, key, value):
        q = "insert into settings (key,value) values('%s','%s')" % (key,value)
        return self.execute(q)
    def delParam(self, key):
        q = "delete from settings where key='%s'" % (key)
        return self.execute(q)
    def updateParam(self, key, value):
        q = "update settings set value = '%s' where key = '%s'" % (value,key)
        return self.execute(q)

    def getCommand(self, alias):
        q = "select value from commands where alias='%s'" % (alias)
        ret = self.select_single(q)
        return ret
    def getCommands(self):
        q = "select alias, real, type from commands order by type"
        ret = self.select_list(q)
        return ret
    def getRandomAnswer(self,quest):
        cur = self.__conn.cursor()
        try:
            cur.execute(
                "select answer from answers where question=? ORDER BY RANDOM() LIMIT 1",
                (quest,),
            )
            row = cur.fetchone()
        finally:
            cur.close()
        return row[0] if row else False
    def getRolls(self):
        q = "select thing, func from rolls"
        list = self.select_list(q)
        ret={}
        for row in list:
            ret[row[0]]=row[1]
        return ret
    def getRandomSticker(self,tag):
        q = "select fileid from stickers where tag LIKE '%s' ORDER BY RANDOM() LIMIT 1;" % ('%'+tag+'%')
        ret=self.select_single(q)
        return ret
    def insertChannel(self, chid, chname):
        q = "insert into channel (id, name) values('%s','%s')" % (chid, chname)
        ret= self.execute(q)
        return ret
    def insertFriend(self, user, chid):
        q = "insert into friends (user, chid) values (%d,'%s') on conflict(user,chid) do nothing" % (user,chid)
        ret=self.execute(q)
        return ret
    def getRandomFriend(self, chid):
        q = "select user from friends where chid='%s' order by random() limit 1;" % (chid)
        ret=self.select_single(q)
        return ret
    def removeFriend(self, user, chid):
        q = "delete from friends where chid='%s' and user =%d" % (str(chid), user)
        ret=self.execute(q)
        return ret
    def addSticker(self, sid, tag):
        q = "insert into stickers (fileid,tag) values('%s','%s')" %(sid,tag)
        ret=self.execute(q)
        return ret
    def getFriendlyChannels(self,uid):
        q = "select chid, name from friends join channel on friends.chid=channel.id where friends.user=%d" % (uid)
        ret=self.select_list(q)
        return ret
    def getChannelPhotoFolders(self):
        q = "select id, pfolder from channel"
        return self.select_list(q)
    def getFriendPhotoFolders(self):
        q = "select chid, user, pfolder from friends"
        return self.select_list(q)
    def hasPhotos(self, channel):
        q = "select 1 from photos where channel=? limit 1"
        cur = self.__conn.cursor()
        cur.execute(q, (str(channel),))
        row = cur.fetchone()
        cur.close()
        return row is not None
    def takeRandomPhoto(self, channel):
        with self.__conn:
            cur = self.__conn.cursor()
            try:
                cur.execute("begin immediate")
                cur.execute(
                    "select file from photos where channel=? and count=0 order by random() limit 1",
                    (str(channel),),
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute("update photos set count=0 where channel=?", (str(channel),))
                    cur.execute(
                        "select file from photos where channel=? and count=0 order by random() limit 1",
                        (str(channel),),
                    )
                    row = cur.fetchone()
                if row is not None:
                    cur.execute(
                        "update photos set count=1 where channel=? and file=?",
                        (str(channel), row[0]),
                    )
                return row[0] if row is not None else False
            finally:
                cur.close()
    def getPhotos(self, channel):
        q = "select file, count from photos where channel=?"
        cur = self.__conn.cursor()
        cur.execute(q, (str(channel),))
        rows = cur.fetchall()
        cur.close()
        return rows
    def addPhoto(self, channel, file):
        q = "insert into photos (channel, file, count) values (?, ?, 0) on conflict(channel, file) do nothing"
        cur = self.__conn.cursor()
        cur.execute(q, (str(channel), file))
        self.__conn.commit()
        cur.close()
        return True
    def removePhoto(self, channel, file):
        q = "delete from photos where channel=? and file=?"
        cur = self.__conn.cursor()
        cur.execute(q, (str(channel), file))
        self.__conn.commit()
        cur.close()
        return True
    def addAnswer(self,question,answer):
        q = "insert into answers (id,answer,question) values((select max(id) from answers)+1,'%s','%s')" % (answer,question)
        ret=self.execute(q)
        return ret
    def addRollSticker(self, alias, tag):
        action = json.dumps({'action': 'sticker', 'tag': tag}, separators=(',', ':'))
        cur = self.__conn.cursor()
        try:
            cur.execute(
                "insert into rolls (thing, func) values (?, ?)",
                (alias, action),
            )
            self.__conn.commit()
        except sqlite3.IntegrityError:
            self.__conn.rollback()
            return False
        finally:
            cur.close()
        return True
    def getAreas(self,tag=''):
        if tag:
            q="select minlat,maxlat,minlong,maxlong,w,INSTR(name, '%s') tag  from areas where tag>0"% (tag)
        else:
            q="select minlat,maxlat,minlong,maxlong,w from areas"
        ret=self.select_list(q)
        return ret
