class VisitLog < ApplicationRecord
  belongs_to :member

  validates :source, presence: true
  validates :visited_at, presence: true
  validates :visited_at, uniqueness: { scope: %i[member_id source] }

  scope :recent_first, -> { order(visited_at: :desc, id: :desc) }

  def self.latest_on(member, day = Time.zone.today)
    where(member_id: member.id, visited_at: day.all_day).recent_first.first
  end
end
