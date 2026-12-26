package org.votustel.companion

import android.app.Application

class CompanionApp : Application() {
    lateinit var repository: CompanionRepository
        private set

    override fun onCreate() {
        super.onCreate()
        Notifications.ensureChannels(this)
        repository = CompanionRepository(this)
    }
}
