class CreateMembers < ActiveRecord::Migration[7.1]
  def up
    create_table :members do |t|
      t.string :name, null: false
      t.string :member_code, null: false
      t.timestamps
    end

    add_index :members, :member_code, unique: true, name: "index_members_on_member_code"
  end

  def down
    drop_table :members
  end
end
