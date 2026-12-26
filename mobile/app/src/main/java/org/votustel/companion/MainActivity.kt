package org.votustel.companion

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import org.votustel.companion.ui.VotustelApp
import org.votustel.companion.ui.VotustelTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val repository = (application as CompanionApp).repository
        setContent {
            VotustelTheme {
                VotustelApp(repository)
            }
        }
    }
}
