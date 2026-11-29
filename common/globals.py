import logging

#
# Logging
#
Log = logging.getLogger("kanbanpms")

#
# APP DETAILS
#
APP_NAME        = "KanbanPMS" # KanbanProductivityManagementSystem
APP_VERSION     = "0.7.1~ui1080p1"
CONFIG_FILE     = "config.json"
STYLES_QSS_FILE = "styles.qss"
MD_CSS_FILE     = "md.css"
DATA_DIRECTORY  = "data"

# CONFIG FILE KEYS
# #
# KEY_QSS_STYLES_FILE = "QssStylesFile"
# KEY_MD_STYLES_FILE  = "MdCssFile"
# KEY_DATA_STORAGE    = "DataStorageDirectory" ## DDB Directory
# KEY_CATEGORIES      = ""

# KEYS
#
KEY_DIR_BASE  = "DIR_BASE"
KEY_STYLE_LOC = "FILE_STYLES_QSS"

KEY_BOARD_NAME       = "BOARD_NAME"
KEY_BG_COLOR         = "BGCOLORS"
KEY_TIMEOUT_AUTOSAVE = "TIMEOUT_AUTOSAVE"
KEY_MD_CSS           = "MD_CSS"

#
# DEFAULT
#
DEF_STYLES           = "styles.qss"
DEF_TITLE            = "KISS Kanban"
DEF_COLUMNS          = ["todo", "in-progress", "paused", "done"]
DEF_CATEGORIES       = ["Essential", "Later", "Never"]
DEF_BGCOLOR          = None  ## take from qss.
DEF_TIMEOUT_AUTOSAVE = 3000
#
# Dimensions
DEF_X = 100
DEF_Y = 100
DEF_W = 1200
DEF_H = 800
#
# NAMES of WIDGETS
#
NAME_MAINWINDOW      = "mainwindow"
NAME_CATEGORYBUTTONS = "category_buttons"
NAME_DELTASKBTN      = "btn-kanban-item-del"
NAME_EDITTASKBTN     = "btn-kanban-item-edit"
NAME_COLUMNMENUBAR   = "col-menubar"
PREFIX_COLUMNMENUBAR = "menubar-"
PREFIX_TITLE         = "title-"
PREFIX_COLUMN        = "column-"
NAME_BOARDTITLEBAR   = "board-title-bar"



#
# DEF markdown sheet:
# 
DEF_MD_SHEET = """
    h1 {
        font-size: 18px;
    }
    
    h2 {
        font-size: 16px;
    }

    h3 {
        font-size: 15px;
    }
    
    h4 {
        font-size: 14px;
    }
    
    p, a, div, body, html {
        font-size: 17px;
        line-height: 20px;
        font-family: "Yusei Magic";
        color: #666;
    }
    
    h1, h2, h3, h4 {
        font-family: "Input";
    }

"""

#
# DEFAULT STYLES QSS
#
DEF_QSS = """
/* General Style */
QWidget {
    background-color: #E5E5E5; /* Light gray, similar to e-ink paper */
    color: #111;  /* Dark gray for readability */
    font-family: "Arial", "Liberation Sans", sans-serif;
    font-size: 14px;
}

/* Buttons */
QPushButton {
    background-color: #E0E0E0; /* Soft gray for button background */
    color: #777;
    border: 0.5px solid #aaa; /* Darker border for contrast */
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 12px;
    font-family: "Input";
}

QPushButton:hover {
    background-color: #F0F0F0; /* Slight change to show hover effect */
    color: #222;
    border: 1px solid #444;
    font-size: 13px;
    padding: 0;
    
}

QPushButton:pressed {
    background-color: #F0F0F0; /* Darker when pressed */
    border: 2px solid black;
}

/* Labels */
/* Entry Fields */
QLineEdit, QTextEdit {
    background-color: #EAEAEA;
    border: 0.5px solid #aaa;
    padding: 5px;
    selection-background-color: #111; /* Inverted selection */
    selection-color: white;
}

/* Scrollbars (Minimalistic, high-contrast) */
QScrollBar:vertical, QScrollBar:horizontal {
    border: 1px solid #666;
    background: #F5F5F5;
    width: 12px;
}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #999;
    border-radius: 3px;
}

QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
    background: #777;
}

/* Checkboxes & Radio Buttons */
QCheckBox, QRadioButton {
    spacing: 6px;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: 16px;
    height: 16px;
}

QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: #111;
    border: 1px solid #333;
}

QCheckBox::indicator:unchecked, QRadioButton::indicator:unchecked {
    background-color: white;
    border: 1px solid #666;
}

/* Combo Box */
QComboBox {
    background-color: #FAFAFA;
    border: 1px solid #666;
    padding: 4px;
}

QComboBox::drop-down {
    border: none;
}

/* Tables */
QTableWidget {
    gridline-color: #AAA;
    background-color: #F5F5F5;
    alternate-background-color: #EDEDED;
}


#column-todo {
    border-right: 1.5px solid red;
    color: red;
}

#column-in-progress {
    border-right: 1.5px solid blueviolet;
    color: blueviolet;
}

#column-completed {
    border-right: 1.5px solid green;
    color: green;
}

#column-in-review {
    border-right: 1.5px solid green;
    color: blue;
}

#column-blocked {
    border-right: 1.5px solid green;
    color: black;
}



#title-label-column {
    font-family:"Azeret Mono";
    font-size: 14px;
    line-height: 17px;
    color: #555;
    font-weight: 500;
}

#title-label-board {
    font-family: "Iosevka Slab";
    font-size: 20px;
    line-height: 25px;
}

KanbanColumnMenuBar {
    max-height: 40px;
}

DroppableColumn {
    border-top: 2px solid #bbb;
    border-right: 1px solid #bbb;
}

DroppableColumn::hover{
    border-top: 4px solid #aaa;
    border-bottom: 1px solid #2b1616;
}

KanbanBoardTitleBar {
    max-height: 50px;
}

MarkdownEditor {
    font-family: "Yusei Magic";
    font-size: 16px;
    line-height: 18px;
    color: #666;
}
"""
