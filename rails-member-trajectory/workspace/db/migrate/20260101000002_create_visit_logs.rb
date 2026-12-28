class CreateVisitLogs < ActiveRecord::Migration[7.1]
  def up
    create_table :visit_logs do |t|
      t.references :member, null: false, foreign_key: true
      t.datetime :visited_at, null: false
      t.string :source, null: false
      t.timestamps
    end

    add_index :visit_logs, %i[member_id visited_at source],
              unique: true,
              name: "index_visit_logs_on_member_time_source"
  end

  def down
    drop_table :visit_logs
  end
end
