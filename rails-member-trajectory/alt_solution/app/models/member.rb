class Member < ApplicationRecord
  has_many :visit_logs, dependent: :destroy

  validates_presence_of :name, :member_code
  validates_uniqueness_of :member_code
end
