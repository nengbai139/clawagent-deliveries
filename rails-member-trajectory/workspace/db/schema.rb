# This file is auto-generated from the current state of the database. Instead
# of editing this file, please use the migrations feature of Active Record to
# incrementally modify your database, and then regenerate this schema definition.
#
# This file is the source Rails uses to define your schema when running `bin/rails
# db:schema:load`. When creating a new database, `bin/rails db:schema:load` tends to
# be faster and is potentially less error prone than running all of your
# migrations from scratch. Old migrations may fail to apply correctly if those
# migrations use external dependencies or application code.
#
# It's strongly recommended that you check this file into your version control system.

ActiveRecord::Schema[7.1].define(version: 2026_01_01_000002) do
  create_table "members", force: :cascade do |t|
    t.string "name", null: false
    t.string "member_code", null: false
    t.datetime "created_at", null: false
    t.datetime "updated_at", null: false
    t.index ["member_code"], name: "index_members_on_member_code", unique: true
  end

  create_table "visit_logs", force: :cascade do |t|
    t.integer "member_id", null: false
    t.datetime "visited_at", null: false
    t.string "source", null: false
    t.datetime "created_at", null: false
    t.datetime "updated_at", null: false
    t.index ["member_id", "visited_at", "source"], name: "index_visit_logs_on_member_time_source", unique: true
    t.index ["member_id"], name: "index_visit_logs_on_member_id"
  end

  add_foreign_key "visit_logs", "members"
end
