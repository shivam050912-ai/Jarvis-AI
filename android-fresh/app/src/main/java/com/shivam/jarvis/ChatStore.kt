package com.shivam.jarvis

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class ChatMessage(val id: Long, val role: String, val text: String)

class ChatStore(context: Context) : SQLiteOpenHelper(context, "jarvis_chat.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun add(role: String, text: String): ChatMessage {
        val values = ContentValues().apply { put("role", role); put("content", text) }
        val id = writableDatabase.insertOrThrow("messages", null, values)
        return ChatMessage(id, role, text)
    }

    fun load(): List<ChatMessage> {
        val result = mutableListOf<ChatMessage>()
        readableDatabase.query("messages", arrayOf("id", "role", "content"), null, null, null, null, "id ASC").use { cursor ->
            while (cursor.moveToNext()) result += ChatMessage(cursor.getLong(0), cursor.getString(1), cursor.getString(2))
        }
        return result
    }

    fun clear() { writableDatabase.delete("messages", null, null) }
}
