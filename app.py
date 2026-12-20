from dotenv import load_dotenv

load_dotenv()

from dbConnector import dbConnector, get_home_path
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    CallbackQueryHandler,
    filters,
)
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from pyparsing import Optional, Word, nums, one_of
import inspect
import logging
import sys
import os
from datetime import datetime
from random import randint, choice, shuffle, seed, sample, uniform
from time import time
from threading import Thread
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from texts import *

_debug = os.environ.get('DEBUG', '').strip().lower() in ('1', 'true', 'yes', 'on')
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG if _debug else logging.INFO,
)

try:
    MAX_MANA = int(os.environ.get('MAX_MANA', '3600'))
except ValueError as exc:
    raise ValueError('MAX_MANA must be a positive integer') from exc
if MAX_MANA < 1:
    raise ValueError('MAX_MANA must be a positive integer')

timezone_name = os.environ.get('TZ')
try:
    DISPLAY_TIMEZONE = (
        ZoneInfo(timezone_name)
        if timezone_name
        else datetime.now().astimezone().tzinfo
    )
except ZoneInfoNotFoundError as exc:
    raise ValueError(f'TZ is not a valid IANA timezone: {timezone_name}') from exc

hpath = get_home_path()
lastseed = time()
chpiclimit = 0
dices = Optional(Word(nums), default='1') + one_of('k K d D') + Word(nums) + Optional(one_of('- + * /') + Word(nums))
db = dbConnector.Instance()
mana = {}
STICKER, CATEGORY = range(2)
CHANNEL, CHSPECIAL, PHOTO = range(3)
QUESTION, ANSWER = range(2)


async def answerTxt(update, context, ans):
    ans = '@' + findUserName(update, context) + ': ' + ans
    await context.bot.send_message(chat_id=update.effective_chat.id, text=ans)


async def answerPicFromPath(update, context, path, caption):
    capt = '@' + findUserName(update, context) + ': ' + caption
    with open(path, 'rb') as photo:
        await context.bot.send_photo(chat_id=update.message.chat.id, photo=photo, caption=capt)


async def sendSticker(update, context, sid):
    await context.bot.send_sticker(chat_id=update.message.chat_id, sticker=sid)


async def sendLocation(update, context, loc):
    await context.bot.send_location(
        chat_id=update.message.chat_id,
        latitude=loc['lat'],
        longitude=loc['long'],
    )


def findUserName(update, context):
    tusername = update.message.from_user.first_name
    if update.message.from_user.last_name:
        tusername = update.message.from_user.last_name
    if update.message.from_user.username:
        tusername = update.message.from_user.username
    return tusername


def addFriend(update, context):
    user = update.message.from_user.id
    chid = update.message.chat.id
    db.insertFriend(user, chid)


async def rmFriend(update, context):
    user = update.message.from_user.id
    chid = update.message.chat.id
    db.removeFriend(user, chid)


def listImgR(p):
    valid_images = [".jpg", ".gif", ".png"]
    lst = []
    for f in os.listdir(p):
        nd = str(p) + '/' + str(f)
        if os.path.isdir(nd):
            lst = lst + listImgR(nd)
        else:
            ext = os.path.splitext(f)[1]
            if ext.lower() not in valid_images:
                continue
            lst.append(p + '/' + f)
    return lst


def listImg(p):
    valid_images = [".jpg", ".gif", ".png"]
    lst = []
    for f in os.listdir(p):
        ext = os.path.splitext(f)[1]
        if ext.lower() not in valid_images:
            continue
        lst.append(p + '/' + f)
    return lst


def rseed():
    global lastseed
    if time() - lastseed > 3600:
        seed(time())
        lastseed = time()
    return True


def randomPicFromPath(d):
    rseed()
    img = choice(listImg(d))
    return img


def rollDice(itype, reroll):
    tmp_ret = []
    roll = randint(1, itype)
    tmp_ret.append(roll)
    if reroll == 1 and roll == itype:
        tmp_ret.extend(rollDice(itype, 1))
    return tmp_ret


def rollDices(d):
    try:
        mod = d[3] + d[4]
    except IndexError:
        mod = ''
    if int(d[0]) > 100:
        d[0] = '100'
    if int(d[2]) > 1024:
        d[2] = '1024'
    if d[1] == 'D' or d[1] == 'K':
        reroll = 1
        if int(d[2]) == 1:
            reroll = 0
    else:
        reroll = 0
    dtab = []
    for each in range(int(d[0])):
        dtab.extend(rollDice(int(d[2]), reroll))
    dtab.sort()
    rresult = '('
    for el in dtab:
        rresult += str(el) + '+'
    rresult = rresult[:-1] + ')' + mod
    total = eval(rresult)
    rresult = rresult + '=' + str(total)
    return rresult


async def _maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


async def start(update, context):
    await answerTxt(update, context, t['start'])


async def roll(update, context):
    try:
        s = context.args[0]
    except (IndexError, TypeError):
        await rollSticker(update, context, 'what')
        return True
    d = None
    for result in dices.scanString(s):
        d = result[0]
    rolldict = db.getRolls()
    if not rolldict:
        await answerTxt(update, context, t['error'])
        return True
    if d:
        await answerTxt(update, context, rollDices(d))
    elif s in rolldict.keys():
        func = rolldict[s]
        context.args = context.args[1:]
        await _maybe_await(eval(func))
    else:
        await rollSticker(update, context, 'what')


async def randMember(update, context):
    chid = update.message.chat.id
    if int(chid) > 0:
        await answerTxt(update, context, t['nogroup'])
        return True
    uid = db.getRandomFriend(str(chid))
    cuser = await context.bot.get_chat_member(chid, uid)
    user = cuser.user
    await answerTxt(update, context, user.name)


async def rollSticker(update, context, tag):
    sid = db.getRandomSticker(tag)
    await sendSticker(update, context, sid)


async def rollPic(update, context):
    path = 'resources/test.png'
    await answerPicFromPath(update, context, path, 'test')


async def rollLocation(update, context):
    a = db.getAreas()
    wa = []
    if not a:
        await answerTxt(update, context, t['error'])
        return True
    for loc in a:
        if loc[4] > 1:
            for i in range(loc[4] - 1):
                wa.append(loc)
    if len(wa) > 0:
        a = a + wa
    area = choice(a)
    loc = {
        "lat": round(uniform(area[0], area[1]), 6),
        "long": round(uniform(area[2], area[3]), 6),
    }
    await sendLocation(update, context, loc)


async def rollChannelPic(update, context):
    global mana
    addFriend(update, context)
    chid = update.message.chat.id
    uid = update.message.from_user.id
    if db.hasPhotos(uid):
        photo_channel = str(uid)
        free_roll = True
    elif db.hasPhotos(chid):
        photo_channel = str(chid)
        free_roll = False
    else:
        await answerTxt(update, context, t['notallowed'])
        return True

    if not free_roll:
        if chid not in mana:
            mana[chid] = 0
        if mana[chid] >= time():
            await answerTxt(update, context, t['nomana'])
            return True

    photo_file = db.takeRandomPhoto(photo_channel)
    if not photo_file:
        await answerTxt(update, context, t['notallowed'])
        return True
    photo_path = _resolve_pic_path(photo_file)
    if not os.path.isfile(photo_path):
        await answerTxt(update, context, t['error'])
        return True

    if free_roll:
        caption = t['freeroll']
    else:
        m = randint(1, MAX_MANA)
        mana[chid] = time() + m
        newtime = datetime.fromtimestamp(mana[chid], DISPLAY_TIMEZONE)
        caption = t['countdown'] + str(m) + 's (' + newtime.strftime("%H:%M:%S") + ')'
    await answerPicFromPath(update, context, photo_path, caption)
    return True


async def question(update, context):
    try:
        q = context.args[0]
    except (IndexError, TypeError):
        await answerTxt(update, context, t['dunno'])
        return True
    a = db.getRandomAnswer(context.args[0])
    if not a:
        a = t['dunno']
    await answerTxt(update, context, a)


async def printUpdate(update, context):
    print(str(update))


async def printChAdmins(update, context):
    group = await context.bot.get_chat_administrators(update.message.chat.id)
    for admin in group:
        print(admin)


async def addChannel(update, context):
    chname = update.message.chat.title
    chid = update.message.chat.id
    ret = 'OK'
    if not db.insertChannel(chid, chname):
        ret = t['error']
    else:
        chdir = hpath + str(chid)
        if not os.path.isdir(chdir):
            try:
                os.mkdir(chdir)
            except OSError:
                ret = t['error']
    await answerTxt(update, context, ret)


def _resolve_pic_path(path):
    pics_root = os.path.realpath(os.path.join(hpath, 'pics'))
    resolved = os.path.realpath(os.path.join(pics_root, path))
    if os.path.commonpath((pics_root, resolved)) != pics_root:
        raise ValueError('Photo paths must be inside STASZEKHOME/pics')
    return resolved


def _list_pic_files(folder, excluded_roots=()):
    pics_root = os.path.realpath(os.path.join(hpath, 'pics'))
    excluded = {os.path.realpath(path) for path in excluded_roots}
    found = set()
    for root, dirs, files in os.walk(folder):
        dirs[:] = [
            name for name in dirs
            if os.path.realpath(os.path.join(root, name)) not in excluded
        ]
        for name in files:
            if os.path.splitext(name)[1].lower() not in {'.jpg', '.gif', '.png'}:
                continue
            path = os.path.join(root, name)
            found.add(os.path.relpath(path, pics_root).replace(os.sep, '/'))
    return found


def _sync_photo_files(channel, files):
    existing = db.getPhotos(channel)
    for file, _count in existing or []:
        if file not in files:
            db.removePhoto(channel, file)
    for file in files:
        db.addPhoto(channel, file)


async def scanPicFolders(update, context):
    channels = db.getChannelPhotoFolders()
    if not channels:
        await answerTxt(update, context, t['error'])
        return True

    friend_folders = {}
    friends = db.getFriendPhotoFolders()
    if friends:
        for chid, uid, folder in friends:
            friend_folders.setdefault(str(chid), []).append((str(uid), folder))

    for chid, channel_folder in channels:
        chid = str(chid)
        channel_folder = _resolve_pic_path(channel_folder) if channel_folder else None
        if channel_folder and not os.path.isdir(channel_folder):
            channel_folder = None

        user_folders = []
        for uid, folder in friend_folders.get(chid, []):
            friend_folder = (
                _resolve_pic_path(folder)
                if folder
                else os.path.join(channel_folder, uid) if channel_folder else None
            )
            if friend_folder and os.path.isdir(friend_folder):
                user_folders.append((uid, friend_folder))

        if channel_folder:
            _sync_photo_files(
                chid,
                _list_pic_files(channel_folder, [folder for _, folder in user_folders]),
            )
        for uid, friend_folder in user_folders:
            _sync_photo_files(uid, _list_pic_files(friend_folder))

    await answerTxt(update, context, 'OK')
    return True


async def addSticker(update, context):
    await answerTxt(update, context, t['addstickerst1'])
    return STICKER


async def addRollSticker(update, context):
    try:
        a = context.args[0]
        s = context.args[1]
    except (IndexError, TypeError):
        await answerTxt(update, context, t['addrollsterr'])
        return True
    comm = "rollSticker(update,context,''%s'')" % (s)
    if db.addRollSticker(comm, a):
        await answerTxt(update, context, t['addrollstok'])
    else:
        await answerTxt(update, context, t['error'])
    return True


async def stickerWait(update, context):
    user_data = context.user_data
    user_data['stickerid'] = update.message.sticker.file_id
    await answerTxt(update, context, t['addstickerst2'])
    return CATEGORY


async def stickerCatWait(update, context):
    user_data = context.user_data
    if db.addSticker(user_data['stickerid'], update.message.text):
        await answerTxt(update, context, t['addstickerst3'])
    else:
        await answerTxt(update, context, t['error'])
    return ConversationHandler.END


async def addchphoto(update, context):
    chlist = db.getFriendlyChannels(update.message.from_user.id)
    if not chlist:
        await answerTxt(update, context, t['notfriend'])
        return ConversationHandler.END
    if len(chlist) == 1:
        user_data = context.user_data
        user_data['phchid'] = chlist[0][0]
        spec = checkSpecialPhotos(chlist[0][0])
        if len(spec) > 0:
            olist = [(t['chphall'], 0)]
            for el in spec:
                try:
                    cuser = await context.bot.get_chat_member(chlist[0][0], int(el))
                except Exception:
                    user_data['specphoto'] = 0
                    await answerTxt(update, context, t['photowait'])
                    return PHOTO
                user = cuser.user
                olist.append((t['chphspec'] + user.name, int(el)))
            buttons = []
            for el in olist:
                buttons.append(InlineKeyboardButton(el[0], callback_data=str(el[1])))
            reply_markup = InlineKeyboardMarkup(buildMenu(buttons, n_cols=1))
            await update.message.reply_text(text=t['specphoto'], reply_markup=reply_markup)
            return CHSPECIAL
        else:
            user_data['specphoto'] = 0
            await answerTxt(update, context, t['photowait'])
            return PHOTO
    else:
        buttons = []
        for el in chlist:
            buttons.append(InlineKeyboardButton(el[1], callback_data=str(el[0])))
        reply_markup = InlineKeyboardMarkup(buildMenu(buttons, n_cols=1))
        await update.message.reply_text(t['choosegroup'], reply_markup=reply_markup)
        return CHANNEL


def buildMenu(buttons, n_cols, header_buttons=None, footer_buttons=None):
    menu = [buttons[i:i + n_cols] for i in range(0, len(buttons), n_cols)]
    if header_buttons:
        menu.insert(0, header_buttons)
    if footer_buttons:
        menu.append(footer_buttons)
    return menu


def checkSpecialPhotos(chid):
    chdir = hpath + str(chid)
    subfolders = [f.name for f in os.scandir(chdir) if f.is_dir()]
    return subfolders


async def chNameWait(update, context):
    user_data = context.user_data
    query = update.callback_query
    await query.answer()
    user_data['phchid'] = query.data
    spec = checkSpecialPhotos(query.data)
    if len(spec) > 0:
        olist = [(t['chphall'], 0)]
        for el in spec:
            try:
                cuser = await context.bot.get_chat_member(query.data, int(el))
            except Exception:
                user_data['specphoto'] = 0
                await query.edit_message_text(text=t['photowait'])
                return PHOTO
            user = cuser.user
            olist.append((t['chphspec'] + user.name, int(el)))
        buttons = []
        for el in olist:
            buttons.append(InlineKeyboardButton(el[0], callback_data=str(el[1])))
        reply_markup = InlineKeyboardMarkup(buildMenu(buttons, n_cols=1))
        await query.edit_message_text(text=t['specphoto'], reply_markup=reply_markup)
        return CHSPECIAL
    else:
        user_data['specphoto'] = 0
        await query.edit_message_text(text=t['photowait'])
        return PHOTO


async def chSpecWait(update, context):
    user_data = context.user_data
    query = update.callback_query
    await query.answer()
    user_data['specphoto'] = query.data
    await query.edit_message_text(text=t['photowait'])
    return PHOTO


async def chPhotoWait(update, context):
    user_data = context.user_data
    file_id = update.message.photo[-1].file_id
    new_file = await context.bot.get_file(file_id)
    if int(user_data['specphoto']) > 0:
        fname = hpath + str(user_data['phchid']) + "/" + str(user_data['specphoto']) + "/" + str(int(time())) + '.jpg'
    else:
        fname = hpath + str(user_data['phchid']) + "/" + str(int(time())) + '.jpg'
    await new_file.download_to_drive(fname)
    await context.bot.send_message(chat_id=update.message.chat_id, text=t['phadded'])
    return ConversationHandler.END


async def addAnswer(update, context):
    try:
        s = context.args[0]
        user_data = context.user_data
        user_data['question'] = s
        await answerTxt(update, context, t['addanswer'])
        return ANSWER
    except (IndexError, TypeError):
        await answerTxt(update, context, t['addquestion'])
        return QUESTION


async def questionWait(update, context):
    user_data = context.user_data
    user_data['question'] = update.message.text
    await answerTxt(update, context, t['addanswer'])
    return ANSWER


async def answerWait(update, context):
    user_data = context.user_data
    if db.addAnswer(user_data['question'], update.message.text):
        await answerTxt(update, context, t['answerok'])
    else:
        await answerTxt(update, context, t['error'])
    return ConversationHandler.END


async def cancel(update, context):
    await answerTxt(update, context, 'CANCELED')
    return ConversationHandler.END


async def timeout(update, context):
    await answerTxt(update, context, t['ctimeout'])
    return ConversationHandler.END


async def help(update, context):
    chid = update.message.chat.id
    helpfile = hpath + str(chid) + '/help.html'
    if not os.path.isfile(helpfile):
        helpfile = './help.html'
    with open(helpfile, 'r', encoding="utf-8") as helpf:
        await update.message.reply_text(helpf.read(), parse_mode='HTML')
    return True


def _admin_ids():
    raw = os.environ.get('ADMIN_IDS')
    if raw:
        ids = [int(part.strip()) for part in raw.split(',') if part.strip()]
        if ids:
            return ids if len(ids) > 1 else ids[0]
    try:
        return int(db.getParam('owner'))
    except (ValueError, TypeError):
        return 1


def main():
    btoken = os.environ.get('TELEGRAM_TOKEN') or db.getParam('token')
    bowner = _admin_ids()

    if not btoken:
        logging.error('No token! Set TELEGRAM_TOKEN in .env or in the database.')
        sys.exit(1)

    application = Application.builder().token(btoken).build()
    owner_filter = filters.User(user_id=bowner)

    def stop_and_restart():
        application.stop_running()
        os.execl(sys.executable, sys.executable, *sys.argv)

    async def restart(update, context):
        await update.message.reply_text(t['restart'])
        Thread(target=stop_and_restart).start()

    comlist = db.getCommands()
    if comlist:
        for com in comlist:
            if com[2] == 1:
                application.add_handler(CommandHandler(com[0], eval(com[1])))
            if com[2] == 2:
                c = com[1].split(" ")
                strf = """async def %s(update, context):
                context.args=%s+list(context.args or [])
                await %s(update, context)
                """ % (com[0], c[1:], c[0])
                exec(strf, globals())
                application.add_handler(CommandHandler(com[0], eval(com[0])))

    application.add_handler(CommandHandler('r', restart, filters=owner_filter))
    application.add_handler(CommandHandler('u', printUpdate, filters=owner_filter))
    application.add_handler(CommandHandler('chadmins', printChAdmins, filters=owner_filter))
    application.add_handler(CommandHandler('help', help))
    application.add_handler(CommandHandler('addchannel', addChannel, filters=owner_filter))
    application.add_handler(CommandHandler('pscan', scanPicFolders, filters=owner_filter))
    application.add_handler(CommandHandler('addrollsticker', addRollSticker, filters=owner_filter))
    application.add_handler(MessageHandler(filters.StatusUpdate.LEFT_CHAT_MEMBER, rmFriend))

    add_sticker_handler = ConversationHandler(
        entry_points=[CommandHandler('addsticker', addSticker, filters=owner_filter)],
        states={
            STICKER: [MessageHandler(filters.Sticker.ALL, stickerWait)],
            CATEGORY: [MessageHandler(filters.TEXT, stickerCatWait)],
            ConversationHandler.TIMEOUT: [MessageHandler(filters.TEXT | filters.COMMAND, timeout)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        conversation_timeout=20,
    )
    application.add_handler(add_sticker_handler)

    add_answer_handler = ConversationHandler(
        entry_points=[CommandHandler('addanswer', addAnswer, filters=owner_filter)],
        states={
            QUESTION: [MessageHandler(filters.TEXT, questionWait)],
            ANSWER: [MessageHandler(filters.TEXT, answerWait)],
            ConversationHandler.TIMEOUT: [MessageHandler(filters.TEXT | filters.COMMAND, timeout)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        conversation_timeout=20,
    )
    application.add_handler(add_answer_handler)

    add_chphoto_handler = ConversationHandler(
        entry_points=[CommandHandler('addpic', addchphoto)],
        states={
            CHANNEL: [CallbackQueryHandler(chNameWait)],
            CHSPECIAL: [CallbackQueryHandler(chSpecWait)],
            PHOTO: [MessageHandler(filters.PHOTO, chPhotoWait)],
            ConversationHandler.TIMEOUT: [MessageHandler(filters.TEXT | filters.COMMAND, timeout)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        conversation_timeout=20,
    )
    application.add_handler(add_chphoto_handler)

    application.run_polling()


if __name__ == '__main__':
    main()
