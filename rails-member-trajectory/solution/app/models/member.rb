class Member < ApplicationRecord
  has_many :visit_logs, dependent: :destroy

  validates :name, presence: true
  validates :member_code, presence: true, uniqueness: true
end
